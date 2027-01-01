"""Command line: validate, render, policy, login, plan, apply."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import auth, engine
from .backends import BackendError
from .backends.drive import DriveBackend
from .backends.local import LocalBackend
from .backends.trello import TrelloBackend
from .config import Config, ConfigError, drive_resources, load, trello_resources
from .policy import Decision, decide

OK, FAILED, CHANGES = 0, 1, 2


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="acac", description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."), help="repository directory")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="check the configuration, templates and guardrails")

    def scope(command):
        command.add_argument("--scope", default="shared", help="shared or private:<user>")

    render = sub.add_parser("render", help="print one document as it would be written")
    render.add_argument("id", help="document id from drive.yaml")
    scope(render)

    policy = sub.add_parser("policy", help="may this agent take this action?")
    policy.add_argument("agent")
    policy.add_argument("action")

    login = sub.add_parser("login", help="sign in to Google Drive")
    login.add_argument("--client-secret", type=Path, required=True)
    scope(login)

    for name, text in (("plan", "show what would change"), ("apply", "make the changes")):
        command = sub.add_parser(name, help=text)
        command.add_argument("--backend", choices=["local", "live"], default="local")
        command.add_argument("--target", choices=["all", "drive", "trello"], default="all")
        scope(command)
        if name == "apply":
            command.add_argument("--yes", action="store_true", help="do not ask first")
            command.add_argument(
                "--overwrite-drift",
                action="store_true",
                help="replace manual edits and restore archived resources",
            )
    return p


def targets(args, config: Config):
    """(label, backend, desired resources) for each selected service."""
    chosen = ["drive", "trello"] if args.target == "all" else [args.target]
    if args.scope != "shared":
        if args.target == "trello":
            raise ConfigError(["the board is shared, so it has no private scope"])
        chosen = ["drive"]
    workspace = config.workspace["id"]
    for name in chosen:
        desired = (
            drive_resources(config, args.scope) if name == "drive" else trello_resources(config)
        )
        if args.backend == "local":
            filename = f"{name}-{args.scope.replace(':', '-')}.json"
            backend = LocalBackend(config.root / ".acac" / filename)
        elif name == "drive":
            # Shared and private trees are separate workspaces, even in one account.
            tag = f"{workspace}/{args.scope}"
            backend = DriveBackend(auth.access_token(args.scope), tag)
        else:
            try:
                key, token = os.environ["TRELLO_API_KEY"], os.environ["TRELLO_TOKEN"]
            except KeyError as exc:
                raise BackendError(f"Set {exc.args[0]}") from None
            backend = TrelloBackend(key, token, workspace)
        yield name, backend, desired


def show(name: str, plan: list[engine.Change]) -> None:
    print(f"\n{name}")
    for c in plan:
        if c.action is not engine.Action.NOOP:
            reason = f"  ({c.reason})" if c.reason else ""
            print(f"  {engine.SYMBOLS[c.action]} {c.action.value:<9} {c.key}  {c.name!r}{reason}")
    counts = {a: sum(c.action is a for c in plan) for a in engine.Action}
    print("  " + ", ".join(f"{n} {a.value}" for a, n in counts.items() if n))


def run_plan(args, config: Config) -> int:
    work = [
        (name, backend, engine.make_plan(backend, desired))
        for name, backend, desired in targets(args, config)
    ]
    for name, _, plan in work:
        show(name, plan)
    actionable = {engine.Action.CREATE, engine.Action.UPDATE, *engine.NEEDS_DECISION}
    pending = [c for _, _, plan in work for c in plan if c.action in actionable]
    if args.command == "plan":
        return CHANGES if pending else OK
    if not pending:
        print("\nNothing to do.")
        return OK
    if not args.yes:
        if not sys.stdin.isatty():
            print("\nNot applied: pass --yes when there is nobody to ask.", file=sys.stderr)
            return FAILED
        if input("\nApply these changes? Type yes: ").strip() != "yes":
            print("Not applied.")
            return FAILED
    skipped = []
    print()
    for _, backend, plan in work:
        skipped += engine.apply_plan(backend, plan, overwrite_drift=args.overwrite_drift, log=print)
    for c in skipped:
        print(f"skipped: {c.key} ({c.reason})")
    if skipped:
        print("Manual changes were kept. Move them into the templates, or use --overwrite-drift.")
    return CHANGES if skipped else OK


def run(args) -> int:
    config = load(args.root)
    if args.command == "validate":
        scopes = ["shared", *(f"private:{u['id']}" for u in config.workspace["users"])]
        count = sum(len(drive_resources(config, s)) for s in scopes)
        count += len(trello_resources(config))
        print(f"Valid: {len(config.agents)} agents, {len(config.roles)} roles, {count} resources.")
        return OK
    if args.command == "render":
        key = f"drive.{args.scope}.{args.id}"
        for res in drive_resources(config, args.scope):
            if res.key == key and res.kind == "document":
                print(res.content)
                return OK
        raise ConfigError([f"no document {args.id} in scope {args.scope}"])
    if args.command == "policy":
        try:
            decision = decide(config, args.agent, args.action)
        except KeyError as exc:
            raise ConfigError([exc.args[0]]) from None
        print(decision.value)
        return {Decision.ALLOW: OK, Decision.APPROVAL: CHANGES, Decision.DENY: FAILED}[decision]
    if args.command == "login":
        drive_resources(config, args.scope)  # rejects an unknown scope before the browser opens
        print(f"Signed in. Token saved to {auth.login(args.client_secret, args.scope)}")
        return OK
    return run_plan(args, config)


def main(argv: list[str] | None = None) -> int:
    try:
        return run(parser().parse_args(argv))
    except ConfigError as exc:
        for problem in exc.problems:
            print(f"config error: {problem}", file=sys.stderr)
    except BackendError as exc:
        print(f"error: {exc}", file=sys.stderr)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
