"""Plan and apply: a three-way comparison of configuration, last apply and live state."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .backends import Backend, BackendError
from .model import PENDING, Live, Resource, fingerprint


class Action(Enum):
    CREATE = "create"
    UPDATE = "update"
    DRIFT = "drift"  # changed by hand since the last apply
    CONFLICT = "conflict"  # changed by hand and in the configuration
    ORPHAN = "orphan"  # created by this tool, no longer in the configuration
    UNMANAGED = "unmanaged"  # made by people next to managed resources
    NOOP = "no-op"


SYMBOLS = {
    Action.CREATE: "+",
    Action.UPDATE: "~",
    Action.DRIFT: "!",
    Action.CONFLICT: "!",
    Action.ORPHAN: "?",
    Action.UNMANAGED: "?",
    Action.NOOP: " ",
}
NEEDS_DECISION = {Action.DRIFT, Action.CONFLICT}


@dataclass
class Change:
    action: Action
    key: str
    name: str
    reason: str = ""
    resource: Resource | None = None
    live: Live | None = None
    observed: str | None = None


def observe(backend: Backend, res: Resource, live: Live) -> str:
    return fingerprint(live.name, backend.read_content(live) if res.managed else "")


def compare(backend: Backend, res: Resource, live: Live | None) -> Change:
    def change(action: Action, reason: str = "", observed: str | None = None) -> Change:
        return Change(action, res.key, res.name, reason, res, live, observed)

    if live is None:
        return change(Action.CREATE)
    if live.archived:
        return change(Action.DRIFT, "archived or moved to trash")
    if not live.tracked:
        return change(Action.NOOP)

    observed = observe(backend, res, live)
    config_changed = live.source_hash != res.source_hash
    edited = live.applied_hash != observed
    if live.applied_hash == PENDING:
        return change(Action.DRIFT, "the last apply was interrupted", observed)
    if edited and config_changed:
        return change(Action.CONFLICT, "edited by hand and changed in the config", observed)
    if edited:
        return change(Action.DRIFT, "edited by hand since the last apply", observed)
    if config_changed:
        return change(Action.UPDATE, "changed in the config", observed)
    return change(Action.NOOP, observed=observed)


def make_plan(backend: Backend, desired: list[Resource]) -> list[Change]:
    """`desired` lists parents before their children."""
    found = backend.discover(desired)
    plan = [compare(backend, res, found.get(res.key)) for res in desired]
    wanted = {res.key for res in desired}
    for key, live in found.items():
        if key in wanted or live.archived:
            continue
        if live.tracked:
            reason = "no longer in the config; never deleted automatically"
            plan.append(Change(Action.ORPHAN, key, live.name, reason, live=live))
        else:
            plan.append(Change(Action.UNMANAGED, key, live.name, "left alone", live=live))
    return plan


def _write(backend: Backend, change: Change, parent: Live | None) -> Live:
    res, live = change.resource, change.live
    # The service may reformat a document, so its hash is known only after reading it back.
    applied = PENDING if res.managed else res.source_hash
    if live is None:
        live = backend.create(res, parent, applied)
    else:
        if live.archived:
            backend.restore(live)
            if not live.tracked:
                return live
        elif observe(backend, res, live) != change.observed:
            raise BackendError(f"{res.key} changed after the plan was made. Run plan again.")
        live = backend.update(res, live, applied)
    if live.name != res.name:
        raise BackendError(f"{res.key}: the name read back is {live.name!r}, not {res.name!r}")
    if res.managed:
        content = backend.read_content(live)
        if res.content.strip() and not content.strip():
            raise BackendError(f"{res.key}: the document is empty after the write")
        backend.stamp(live, fingerprint(live.name, content))
    return live


def apply_plan(
    backend: Backend,
    plan: list[Change],
    *,
    overwrite_drift: bool = False,
    log: Callable[[str], None] = lambda _: None,
) -> list[Change]:
    """Carry out a plan. Returns the changes that were skipped and need a person."""
    live = {c.key: c.live for c in plan if c.live}
    skipped = []
    for change in plan:
        if change.action in NEEDS_DECISION and not overwrite_drift:
            skipped.append(change)
            continue
        if change.action not in {Action.CREATE, Action.UPDATE, *NEEDS_DECISION}:
            continue
        parent_key = change.resource.parent
        parent = live.get(parent_key) if parent_key else None
        if change.action is Action.CREATE and parent and parent.archived:
            change.reason = f"its parent {parent_key} is archived"
            skipped.append(change)
            continue
        live[change.key] = _write(backend, change, parent)
        log(f"{change.action.value}: {change.key}")
    return skipped
