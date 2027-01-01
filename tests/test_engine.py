import pytest
from conftest import edit

from acac.backends import BackendError
from acac.backends.local import LocalBackend
from acac.cli import main
from acac.config import drive_resources, load
from acac.engine import Action, apply_plan, make_plan
from acac.model import PENDING

START = "drive.shared.start-here"
INBOX = "drive.shared.inbox"


@pytest.fixture
def backend(root, config):
    backend = LocalBackend(root / "state.json")
    apply_plan(backend, make_plan(backend, drive_resources(config)))
    return backend


def item(backend, key):
    return next(i for i in backend.items.values() if i["key"] == key)


def plan(backend, root):
    return make_plan(backend, drive_resources(load(root)))


def actions(changes):
    return {c.key: c.action for c in changes if c.action is not Action.NOOP}


def test_second_plan_is_empty(backend, root):
    assert actions(plan(backend, root)) == {}


def test_config_change_updates_only_affected_documents(backend, root):
    edit(root / "templates/system/memory.md", "where things go", "where to put things")
    changes = plan(backend, root)
    assert actions(changes) == {"drive.shared.proc-memory": Action.UPDATE}
    apply_plan(backend, changes)
    assert "where to put things" in item(backend, "drive.shared.proc-memory")["content"]
    assert actions(plan(backend, root)) == {}


def test_manual_edit_is_kept_unless_overwritten(backend, root):
    item(backend, START)["content"] += "\nAdded by hand"
    changes = plan(backend, root)
    assert actions(changes) == {START: Action.DRIFT}
    assert [c.key for c in apply_plan(backend, changes)] == [START]
    assert "Added by hand" in item(backend, START)["content"]

    apply_plan(backend, plan(backend, root), overwrite_drift=True)
    assert "Added by hand" not in item(backend, START)["content"]


def test_edit_on_both_sides_is_a_conflict(backend, root):
    item(backend, START)["content"] += "\nAdded by hand"
    edit(root / "config/workspace.yaml", '"1.0"', '"1.1"')
    assert actions(plan(backend, root)) == {START: Action.CONFLICT}


def test_seed_content_belongs_to_the_agents(backend, root):
    item(backend, INBOX)["content"] += "\n[OPEN] a new message"
    edit(root / "templates/inbox.md", "Hand-offs", "Messages")
    assert actions(plan(backend, root)) == {}


def test_edit_between_plan_and_apply_stops_the_write(backend, root):
    edit(root / "config/workspace.yaml", '"1.0"', '"1.1"')
    changes = plan(backend, root)
    item(backend, START)["content"] += "\nAdded by hand"
    with pytest.raises(BackendError, match="Run plan again"):
        apply_plan(backend, changes)
    assert "Added by hand" in item(backend, START)["content"]


def test_interrupted_apply_is_reported(backend, root):
    item(backend, START)["applied"] = PENDING
    (change,) = [c for c in plan(backend, root) if c.action is not Action.NOOP]
    assert change.action is Action.DRIFT
    assert "interrupted" in change.reason


def test_removed_document_is_an_orphan_and_survives(backend, root):
    edit(
        root / "config/drive.yaml",
        "    - {id: journal, name: 04_JOURNAL, template: journal.md, mode: seed}\n",
        "",
    )
    changes = plan(backend, root)
    assert actions(changes)["drive.shared.journal"] is Action.ORPHAN
    apply_plan(backend, changes, overwrite_drift=True)
    assert item(backend, "drive.shared.journal")


def test_archived_document_is_restored_only_on_request(backend, root):
    item(backend, INBOX)["archived"] = True
    apply_plan(backend, plan(backend, root))
    assert item(backend, INBOX)["archived"]
    apply_plan(backend, plan(backend, root), overwrite_drift=True)
    assert not item(backend, INBOX)["archived"]


def test_nothing_is_created_inside_an_archived_folder(backend, root):
    item(backend, "drive.shared.system")["archived"] = True
    key = "drive.shared.proc-memory"
    backend.items = {i: v for i, v in backend.items.items() if v["key"] != key}
    skipped = {c.key: c.reason for c in apply_plan(backend, plan(backend, root))}
    assert "archived" in skipped[key]


def test_exit_codes(root, capsys):
    base = ["--root", str(root)]
    assert main([*base, "plan"]) == 2
    assert main([*base, "apply"]) == 1  # no terminal to confirm in
    assert main([*base, "apply", "--yes"]) == 0
    assert main([*base, "plan"]) == 0
    assert main([*base, "policy", "claude-alex", "message.send"]) == 2
    assert main([*base, "policy", "nobody", "message.send"]) == 1
