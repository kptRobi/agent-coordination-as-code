"""Trello backend.

Boards and cards carry a marker line in their description. Lists have no field for
metadata, so they are matched by name within the managed board.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..model import Live, Resource
from .base import BackendError
from .http import Http

API = "https://api.trello.com/1"
MARKER = re.compile(r"managed-by: acac workspace=(\S+) key=(\S+) source=(\S+) applied=(\S+)")


class TrelloBackend:
    def __init__(self, api_key: str, token: str, workspace: str, session=None, **kwargs):
        self.workspace = workspace
        # A header rather than query parameters keeps the token out of URLs and logs.
        auth = f'OAuth oauth_consumer_key="{api_key}", oauth_token="{token}"'
        self.http = Http(API, {"Authorization": auth}, session, **kwargs)
        self.kinds: dict[str, str] = {}
        self.descriptions: dict[str, str] = {}
        self.board_id: str | None = None

    def _marker(self, key: str, source: str, applied: str) -> str:
        return (
            f"managed-by: acac workspace={self.workspace} key={key} "
            f"source={source} applied={applied}"
        )

    def _marked(self, item: dict, kind: str) -> Live | None:
        match = MARKER.search(item.get("desc") or "")
        if not match or match[1] != self.workspace:
            return None
        self.kinds[item["id"]] = kind
        self.descriptions[item["id"]] = item["desc"]
        return Live(match[2], item["id"], item["name"], match[3], match[4], item["closed"])

    def _get(self, path: str, **params) -> list[dict]:
        return self.http.request("GET", path, params=params).json()

    def _add(self, found: dict[str, Live], live: Live) -> None:
        """An open item wins over an archived one; two open items are ambiguous."""
        other = found.get(live.key)
        if other and not other.archived and not live.archived:
            raise BackendError(
                f"Two Trello items claim {live.key}: {other.id} and {live.id}. "
                "Resolve this by hand."
            )
        if other is None or other.archived:
            found[live.key] = live

    def discover(self, desired: Iterable[Resource]) -> dict[str, Live]:
        found: dict[str, Live] = {}
        for item in self._get("/members/me/boards", filter="all", fields="name,desc,closed"):
            if live := self._marked(item, "boards"):
                self._add(found, live)
        board = next(iter(found.values()), None)
        if board is None:
            return found
        self.board_id = board.id

        wanted = {r.name: r.key for r in desired if r.kind == "list"}
        for item in self._get(f"/boards/{board.id}/lists", filter="all", fields="name,closed"):
            key = wanted.get(item["name"])
            if key is None and item["closed"]:
                continue
            self.kinds[item["id"]] = "lists"
            self._add(
                found,
                Live(
                    key or f"trello.list.unmanaged:{item['id']}",
                    item["id"],
                    item["name"],
                    archived=item["closed"],
                    tracked=False,
                ),
            )
        for item in self._get(f"/boards/{board.id}/cards/all", fields="name,desc,closed"):
            if live := self._marked(item, "cards"):
                self._add(found, live)
        return found

    def read_content(self, live: Live) -> str:
        raise BackendError("Trello content belongs to people and is never compared")

    def create(self, res: Resource, parent: Live | None, applied_hash: str) -> Live:
        desc = "\n\n".join(
            part
            for part in (res.content, self._marker(res.key, res.source_hash, applied_hash))
            if part
        )
        if res.kind == "board":
            path = "/boards/"
            params = {
                "name": res.name,
                "desc": desc,
                "defaultLists": "false",
                "prefs_permissionLevel": "private",
            }
        elif res.kind == "list":
            path = "/lists"
            params = {"name": res.name, "idBoard": parent.id, "pos": "bottom"}
        else:
            path = "/cards"
            params = {"name": res.name, "idList": parent.id, "desc": desc, "pos": "top"}
        item = self.http.request("POST", path, json=params).json()
        self.kinds[item["id"]] = {"board": "boards", "list": "lists", "card": "cards"}[res.kind]
        self.descriptions[item["id"]] = desc
        return Live(
            res.key,
            item["id"],
            item["name"],
            res.source_hash,
            applied_hash,
            tracked=res.kind != "list",
        )

    def _put(self, live: Live, **params) -> dict:
        return self.http.request("PUT", f"/{self.kinds[live.id]}/{live.id}", json=params).json()

    def update(self, res: Resource, live: Live, applied_hash: str) -> Live:
        """Rename. The description belongs to people, so only the marker line changes."""
        marker = self._marker(res.key, res.source_hash, applied_hash)
        desc = MARKER.sub(lambda _: marker, self.descriptions[live.id])
        item = self._put(live, name=res.name, desc=desc)
        self.descriptions[live.id] = desc
        return Live(res.key, live.id, item["name"], res.source_hash, applied_hash)

    def stamp(self, live: Live, applied_hash: str) -> None:
        raise BackendError("Trello resources are stamped when they are written")

    def restore(self, live: Live) -> None:
        self._put(live, closed=False)
