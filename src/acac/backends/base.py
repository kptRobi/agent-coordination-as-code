from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from ..model import Live, Resource


class BackendError(RuntimeError):
    """A service call failed, or the service is in a state the tool must not guess about."""


class Backend(Protocol):
    """Thin adapter. All decisions are made by the engine, never here.

    There is deliberately no delete operation.
    """

    def discover(self, desired: Iterable[Resource]) -> dict[str, Live]: ...

    def read_content(self, live: Live) -> str: ...

    def create(self, res: Resource, parent: Live | None, applied_hash: str) -> Live: ...

    def update(self, res: Resource, live: Live, applied_hash: str) -> Live: ...

    def stamp(self, live: Live, applied_hash: str) -> None: ...

    def restore(self, live: Live) -> None: ...
