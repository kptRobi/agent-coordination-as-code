"""Google Drive backend.

State lives on the files themselves, in private `appProperties`, so there is no state
file to lose or leak. With the `drive.file` scope the tool can only reach files it
created; the rest of the account is invisible to it.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable

from ..model import Live, Resource
from .base import BackendError
from .http import Http

API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3"
FOLDER = "application/vnd.google-apps.folder"
DOCUMENT = "application/vnd.google-apps.document"
FIELDS = "id,name,trashed,appProperties"


class DriveBackend:
    def __init__(self, token: str, workspace: str, session=None, **kwargs):
        self.workspace = workspace
        self.http = Http(API, {"Authorization": f"Bearer {token}"}, session, **kwargs)

    def _live(self, item: dict) -> Live:
        props = item.get("appProperties", {})
        return Live(
            props.get("acac_key", ""),
            item["id"],
            item["name"],
            props.get("acac_source"),
            props.get("acac_applied"),
            item.get("trashed", False),
        )

    def discover(self, desired: Iterable[Resource]) -> dict[str, Live]:
        found: dict[str, Live] = {}
        params = {
            "q": f"appProperties has {{ key='acac_workspace' and value='{self.workspace}' }}",
            "fields": f"nextPageToken,files({FIELDS})",
            "pageSize": 100,
        }
        while True:
            page = self.http.request("GET", "/files", params=params).json()
            for item in page.get("files", []):
                live = self._live(item)
                other = found.get(live.key)
                if other and other.archived == live.archived:
                    raise BackendError(
                        f"Two Drive files claim {live.key}: {other.id} and {live.id}. "
                        "Resolve this by hand."
                    )
                if other is None or other.archived:
                    found[live.key] = live
            if not page.get("nextPageToken"):
                return found
            params["pageToken"] = page["nextPageToken"]

    def read_content(self, live: Live) -> str:
        response = self.http.request(
            "GET", f"/files/{live.id}/export", params={"mimeType": "text/markdown"}
        )
        return response.content.decode("utf-8")

    def _send(self, method: str, path: str, metadata: dict, content: str | None) -> Live:
        """Write metadata, plus content when given, in a single request."""
        if content is None:
            response = self.http.request(
                method, f"{API}{path}", params={"fields": FIELDS}, json=metadata
            )
            return self._live(response.json())
        boundary = uuid.uuid4().hex
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{json.dumps(metadata)}\r\n"
            f"--{boundary}\r\nContent-Type: text/markdown; charset=UTF-8\r\n\r\n"
            f"{content}\r\n--{boundary}--\r\n"
        ).encode()
        response = self.http.request(
            method,
            f"{UPLOAD}{path}",
            params={"uploadType": "multipart", "fields": FIELDS},
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            data=body,
        )
        return self._live(response.json())

    def create(self, res: Resource, parent: Live | None, applied_hash: str) -> Live:
        metadata = {
            "name": res.name,
            "mimeType": FOLDER if res.kind == "folder" else DOCUMENT,
            "appProperties": {
                "acac_workspace": self.workspace,
                "acac_key": res.key,
                "acac_source": res.source_hash,
                "acac_applied": applied_hash,
            },
        }
        if parent:
            metadata["parents"] = [parent.id]
        content = res.content if res.kind == "document" else None
        return self._send("POST", "/files", metadata, content)

    def update(self, res: Resource, live: Live, applied_hash: str) -> Live:
        metadata = {
            "name": res.name,
            "appProperties": {"acac_source": res.source_hash, "acac_applied": applied_hash},
        }
        content = res.content if res.managed else None
        return self._send("PATCH", f"/files/{live.id}", metadata, content)

    def stamp(self, live: Live, applied_hash: str) -> None:
        self._send(
            "PATCH", f"/files/{live.id}", {"appProperties": {"acac_applied": applied_hash}}, None
        )

    def restore(self, live: Live) -> None:
        self._send("PATCH", f"/files/{live.id}", {"trashed": False}, None)
