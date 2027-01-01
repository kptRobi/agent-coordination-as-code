"""A JSON file that stands in for Drive and Trello: no accounts or network needed."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from ..model import Live, Resource


class LocalBackend:
    def __init__(self, path: Path):
        self.path = path
        self.items: dict[str, dict] = json.loads(path.read_text()) if path.exists() else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, indent=2) + "\n")

    def _live(self, item_id: str) -> Live:
        i = self.items[item_id]
        return Live(i["key"], item_id, i["name"], i["source"], i["applied"], i["archived"])

    def discover(self, desired: Iterable[Resource]) -> dict[str, Live]:
        return {item["key"]: self._live(item_id) for item_id, item in self.items.items()}

    def read_content(self, live: Live) -> str:
        return self.items[live.id]["content"]

    def create(self, res: Resource, parent: Live | None, applied_hash: str) -> Live:
        item_id = f"local-{len(self.items) + 1}"
        self.items[item_id] = {
            "key": res.key,
            "name": res.name,
            "parent": parent.id if parent else None,
            "content": res.content,
            "source": res.source_hash,
            "applied": applied_hash,
            "archived": False,
        }
        self._save()
        return self._live(item_id)

    def update(self, res: Resource, live: Live, applied_hash: str) -> Live:
        item = self.items[live.id]
        item.update(name=res.name, source=res.source_hash, applied=applied_hash)
        if res.managed:
            item["content"] = res.content
        self._save()
        return self._live(live.id)

    def stamp(self, live: Live, applied_hash: str) -> None:
        self.items[live.id]["applied"] = applied_hash
        self._save()

    def restore(self, live: Live) -> None:
        self.items[live.id]["archived"] = False
        self._save()
