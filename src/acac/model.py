"""Types shared by the engine and the backends."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

# Marks a managed document whose upload started but was never read back.
PENDING = "pending"


def fingerprint(name: str, content: str = "") -> str:
    """Short, stable hash of what the engine compares for a resource."""
    normalised = "\n".join(line.rstrip() for line in content.strip().splitlines())
    return hashlib.sha256(f"{name}\0{normalised}".encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Resource:
    """Something the configuration says should exist."""

    key: str
    kind: str  # folder | document | board | list | card
    name: str
    parent: str | None = None
    content: str = ""
    managed: bool = False  # True: the repository owns the content, not only the name

    @property
    def source_hash(self) -> str:
        return fingerprint(self.name, self.content if self.managed else "")


@dataclass
class Live:
    """Something that exists in the service."""

    key: str
    id: str
    name: str
    source_hash: str | None = None  # configuration at the last apply
    applied_hash: str | None = None  # what the service returned right after that apply
    archived: bool = False
    tracked: bool = True  # False: matched by name only, the service holds no hashes
