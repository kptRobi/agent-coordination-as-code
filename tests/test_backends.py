"""Backends against in-memory fakes of the two HTTP APIs."""

import json
import re

import pytest
import requests

from acac.backends import BackendError
from acac.backends.drive import DOCUMENT, DriveBackend
from acac.backends.http import Http
from acac.backends.trello import TrelloBackend
from acac.config import drive_resources, trello_resources
from acac.engine import Action, apply_plan, make_plan


def reply(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    return response


class FakeDrive:
    """Reformats Markdown on import, as a real conversion does."""

    def __init__(self):
        self.files = {}
        self.contents = {}

    def request(self, method, url, headers, timeout, params=None, json=None, data=None):
        assert headers["Authorization"] == "Bearer token"
        if url.endswith("/export"):
            return reply(self.contents[url.split("/")[-2]])
        if method == "GET":
            assert "value='demo/shared'" in params["q"]
            # One file a page, so that every listing exercises paging.
            files = list(self.files.values())
            start = int(params.get("pageToken", 0))
            page = {"files": files[start : start + 1]}
            if start + 1 < len(files):
                page["nextPageToken"] = str(start + 1)
            return reply(page)
        metadata, content = json, None
        if data:
            assert params["uploadType"] == "multipart"
            metadata, content = self.parse(headers["Content-Type"], data.decode())
        if method == "POST":
            file_id = f"file{len(self.files)}"
            self.files[file_id] = {"id": file_id, "trashed": False, "appProperties": {}}
        else:
            file_id = url.rsplit("/", 1)[1]
        props = metadata.pop("appProperties", {})
        assert all(len((k + v).encode()) <= 124 for k, v in props.items())
        self.files[file_id].update(metadata)
        self.files[file_id]["appProperties"].update(props)
        if content is not None:
            self.contents[file_id] = content.replace("- ", "* ")
        return reply(self.files[file_id])

    @staticmethod
    def parse(content_type, body):
        boundary = re.search("boundary=(.+)", content_type)[1]
        _, meta, content, end = body.split(f"--{boundary}")
        assert end == "--\r\n"
        meta, content = (part.split("\r\n\r\n", 1)[1] for part in (meta, content))
        return json.loads(meta), content.removesuffix("\r\n")


class FakeTrello:
    def __init__(self):
        self.items = {"boards": {}, "lists": {}, "cards": {}}

    def request(self, method, url, headers, timeout, params=None, json=None):
        assert "secret" not in url and "secret" in headers["Authorization"]
        parts = url.removeprefix("https://api.trello.com/1/").strip("/").split("/")
        if method == "GET":
            kind = "cards" if parts[-1] == "all" else parts[-1]
            return reply(list(self.items[kind].values()))
        store = self.items[parts[0]]
        if method == "POST":
            item_id = f"{parts[0]}{len(store)}"
            store[item_id] = {"id": item_id, "closed": False}
        else:
            item_id = parts[1]
        store[item_id].update(json)
        return reply(store[item_id])


def changed(plan):
    return {c.key: c.action for c in plan if c.action is not Action.NOOP}


def test_drive_round_trip(config):
    fake = FakeDrive()
    backend = DriveBackend("token", "demo/shared", session=fake)
    desired = drive_resources(config)
    assert apply_plan(backend, make_plan(backend, desired)) == []
    # The service changed the formatting, and that alone must not look like an edit.
    assert changed(make_plan(backend, desired)) == {}

    names = {f["name"]: f for f in fake.files.values()}
    assert names["AGENTS"]["parents"] == [names["System"]["id"]]
    assert names["AGENTS"]["mimeType"] == DOCUMENT

    fake.contents[names["AGENTS"]["id"]] += "\nAdded by hand"
    names["03_INBOX"]["trashed"] = True
    assert changed(make_plan(backend, desired)) == {
        "drive.shared.proc-agents": Action.DRIFT,
        "drive.shared.inbox": Action.DRIFT,
    }
    apply_plan(backend, make_plan(backend, desired), overwrite_drift=True)
    assert changed(make_plan(backend, desired)) == {}


def test_drive_refuses_to_guess_between_duplicates(config):
    fake = FakeDrive()
    backend = DriveBackend("token", "demo/shared", session=fake)
    desired = drive_resources(config)
    apply_plan(backend, make_plan(backend, desired))
    fake.files["copy"] = {**fake.files["file0"], "id": "copy"}
    with pytest.raises(BackendError, match="Two Drive files"):
        make_plan(backend, desired)


def test_trello_round_trip(config):
    fake = FakeTrello()
    backend = TrelloBackend("key", "secret", "demo", session=fake)
    desired = trello_resources(config)
    apply_plan(backend, make_plan(backend, desired))
    assert changed(make_plan(backend, desired)) == {}

    fake.items["lists"]["own"] = {"id": "own", "name": "Ideas", "closed": False}
    fake.items["lists"]["lists0"]["closed"] = True
    fake.items["cards"]["cards0"]["desc"] = "Our own note\n" + fake.items["cards"]["cards0"]["desc"]
    plan = make_plan(backend, desired)
    assert changed(plan) == {
        "trello.list.this-week": Action.DRIFT,
        "trello.list.unmanaged:own": Action.UNMANAGED,
    }
    apply_plan(backend, plan, overwrite_drift=True)
    assert not fake.items["lists"]["lists0"]["closed"]


def test_trello_rename_keeps_the_description(root, config):
    fake = FakeTrello()
    backend = TrelloBackend("key", "secret", "demo", session=fake)
    apply_plan(backend, make_plan(backend, trello_resources(config)))
    card = fake.items["cards"]["cards0"]
    card["desc"] = "Our own note\n" + card["desc"]
    config.trello["guide_card"]["name"] = "Read me first"
    plan = make_plan(backend, trello_resources(config))
    assert changed(plan) == {"trello.card.guide": Action.UPDATE}
    apply_plan(backend, plan)
    assert card["name"] == "Read me first"
    assert card["desc"].startswith("Our own note\n")
    assert changed(make_plan(backend, trello_resources(config))) == {}


@pytest.mark.parametrize(
    ("method", "statuses", "calls", "succeeds"),
    [
        ("GET", [503, 200], 2, True),
        ("POST", [429, 200], 2, True),
        ("POST", [503, 200], 1, False),  # repeating it could create a duplicate
        ("GET", [429] * 9, 4, False),
    ],
)
def test_retries(method, statuses, calls, succeeds):
    class Session:
        count = 0

        def request(self, *args, **kwargs):
            self.count += 1
            return reply({}, statuses[self.count - 1])

    session = Session()
    http = Http("https://service.example", {}, session, sleep=lambda _: None)
    if succeeds:
        http.request(method, "/x")
    else:
        with pytest.raises(BackendError):
            http.request(method, "/x")
    assert session.count == calls
