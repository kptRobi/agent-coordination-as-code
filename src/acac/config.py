"""Loads the YAML files, checks them and turns them into resources."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError

from .model import Resource

ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class ConfigError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class Config:
    root: Path
    workspace: dict
    agents: list[dict]
    actions: dict[str, dict]
    roles: dict[str, dict]
    drive: dict
    trello: dict


def load(root: Path) -> Config:
    def read(name: str) -> dict:
        path = root / "config" / f"{name}.yaml"
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError([f"{path}: {exc}"]) from exc
        if not isinstance(data, dict):
            raise ConfigError([f"{path}: expected a mapping"])
        return data

    try:
        permissions = read("permissions")
        config = Config(
            root,
            read("workspace"),
            read("agents")["agents"],
            permissions["actions"],
            permissions["roles"],
            read("drive"),
            read("trello"),
        )
        problems = check(config)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ConfigError([f"missing or malformed field: {exc}"]) from exc
    if problems:
        raise ConfigError(problems)
    return config


def _duplicates(values: list[str]) -> set[str]:
    return {v for v in values if values.count(v) > 1}


def check(config: Config) -> list[str]:
    """Every problem in the configuration, not only the first."""
    problems = []
    users = [u["id"] for u in config.workspace["users"]]
    for value in [config.workspace["id"], *users]:
        if not ID.fullmatch(value):
            problems.append(f"id {value!r} must be lower-case words joined by hyphens")

    agent_ids = [a["id"] for a in config.agents]
    problems += [f"duplicate agent {a}" for a in sorted(_duplicates(agent_ids))]
    for agent in config.agents:
        if agent["user"] not in users:
            problems.append(f"agent {agent['id']}: unknown user {agent['user']}")
        if not ID.fullmatch(agent["id"]) or not agent["id"].endswith(f"-{agent['user']}"):
            problems.append(f"agent {agent['id']}: id must be <assistant>-{agent['user']}")
        if agent["role"] not in config.roles:
            problems.append(f"agent {agent['id']}: unknown role {agent['role']}")

    for action, flags in config.actions.items():
        # Catches a misspelt safety flag, and an unquoted comma cutting a description short.
        for key in sorted(set(flags) - {"description", "irreversible", "outward"}):
            problems.append(f"action {action}: unknown field {key!r}")
        if not flags.get("description"):
            problems.append(f"action {action}: no description")

    for name, role in config.roles.items():
        for action in [*role["allow"], *role["approval"]]:
            if action not in config.actions:
                problems.append(f"role {name}: unknown action {action}")
        for action in sorted(set(role["allow"]) & set(role["approval"])):
            problems.append(f"role {name}: {action} is both allowed and needs approval")
        for action in role["allow"]:
            flags = config.actions.get(action, {})
            risky = [f for f in ("irreversible", "outward") if flags.get(f)]
            if risky:
                problems.append(
                    f"role {name}: {action} is {' and '.join(risky)}, so it needs approval"
                )

    for area in ("shared", "private"):
        section = config.drive[area]
        folders = [f["id"] for f in section["folders"]]
        documents = section["documents"]
        ids = ["root", *folders, *(d["id"] for d in documents)]
        problems += [f"drive.{area}: duplicate id {i}" for i in sorted(_duplicates(ids))]
        for doc in documents:
            if doc["mode"] not in ("managed", "seed"):
                problems.append(f"drive.{area}.{doc['id']}: mode must be managed or seed")
            if doc.get("folder") and doc["folder"] not in folders:
                problems.append(f"drive.{area}.{doc['id']}: unknown folder {doc['folder']}")
            if not (config.root / "templates" / doc["template"]).is_file():
                problems.append(f"drive.{area}.{doc['id']}: no template {doc['template']}")

    lists = [item["name"] for item in config.trello["lists"]]
    problems += [f"trello: duplicate list {n}" for n in sorted(_duplicates(lists))]
    guide = config.trello["guide_card"]
    if guide["list"] not in lists:
        problems.append(f"trello: guide card uses unknown list {guide['list']}")
    if not (config.root / "templates" / guide["template"]).is_file():
        problems.append(f"trello: no template {guide['template']}")
    return problems


class Renderer:
    def __init__(self, config: Config):
        self.env = Environment(
            loader=FileSystemLoader(config.root / "templates"),
            undefined=StrictUndefined,  # a typo in a template is an error, not an empty string
            keep_trailing_newline=True,
            autoescape=False,
        )
        shared = config.drive["shared"]
        folder_names = {f["id"]: f["name"] for f in shared["folders"]}
        self.context = {
            "workspace": config.workspace,
            "agents": config.agents,
            "actions": config.actions,
            "roles": config.roles,
            "documents": [
                {"id": d["id"], "name": d["name"], "folder": folder_names.get(d.get("folder"))}
                for d in shared["documents"]
            ],
            "board": {"name": config.trello["board"], "lists": config.trello["lists"]},
        }

    def __call__(self, template: str, **extra) -> str:
        try:
            return self.env.get_template(template).render(**self.context, **extra)
        except TemplateError as exc:
            raise ConfigError([f"template {template}: {exc}"]) from exc


def drive_resources(config: Config, scope: str = "shared") -> list[Resource]:
    """Resources for `shared` or `private:<user>`, parents first."""
    area, _, user_id = scope.partition(":")
    extra = {}
    if area == "private":
        owner = next((u for u in config.workspace["users"] if u["id"] == user_id), None)
        if owner is None:
            raise ConfigError([f"scope {scope}: unknown user"])
        extra["owner"] = owner
    elif scope != "shared":
        raise ConfigError([f"scope {scope}: use shared or private:<user>"])

    section = config.drive[area]
    prefix = f"drive.{scope}"
    render = Renderer(config)
    root = Resource(f"{prefix}.root", "folder", section["root"])
    folders = [
        Resource(f"{prefix}.{f['id']}", "folder", f["name"], root.key) for f in section["folders"]
    ]
    documents = [
        Resource(
            f"{prefix}.{d['id']}",
            "document",
            d["name"],
            f"{prefix}.{d.get('folder', 'root')}",
            render(d["template"], **extra),
            d["mode"] == "managed",
        )
        for d in section["documents"]
    ]
    return [root, *folders, *documents]


def trello_resources(config: Config) -> list[Resource]:
    board = Resource("trello.board", "board", config.trello["board"])
    lists = [
        Resource(
            f"trello.list.{item['name'].lower().replace(' ', '-')}", "list", item["name"], board.key
        )
        for item in config.trello["lists"]
    ]
    guide = config.trello["guide_card"]
    parent = next(r.key for r in lists if r.name == guide["list"])
    content = Renderer(config)(guide["template"])
    return [board, *lists, Resource("trello.card.guide", "card", guide["name"], parent, content)]
