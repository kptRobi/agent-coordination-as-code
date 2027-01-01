import pytest
from conftest import edit

from acac.config import ConfigError, drive_resources, load, trello_resources
from acac.policy import Decision, decide


@pytest.mark.parametrize(
    ("file", "old", "new", "message"),
    [
        ("permissions", "      - mail.read", "      - message.send", "so it needs approval"),
        ("permissions", "      - mail.read", "      - mail.reed", "unknown action mail.reed"),
        ("permissions", "irreversible: true", "ireversible: true", "unknown field 'ireversible'"),
        ("agents", "user: sam", "user: kim", "unknown user kim"),
        ("agents", "id: claude-sam", "id: claude-alex", "duplicate agent claude-alex"),
        ("agents", "id: claude-sam", "id: claude", "id must be <assistant>-sam"),
        ("drive", "folder: topics", "folder: topic", "unknown folder topic"),
        ("drive", "now.md", "later.md", "no template later.md"),
        ("trello", "list: Backlog", "list: Later", "unknown list Later"),
    ],
)
def test_invalid_config_is_refused(root, file, old, new, message):
    edit(root / "config" / f"{file}.yaml", old, new)
    with pytest.raises(ConfigError, match=message):
        load(root)


def test_unknown_template_variable_is_an_error(root):
    edit(root / "templates/start_here.md", "workspace.timezone", "workspace.timezoen")
    with pytest.raises(ConfigError, match="timezoen"):
        drive_resources(load(root))


def test_protocol_shows_the_configured_permissions(config):
    text = next(r.content for r in drive_resources(config) if r.key.endswith("start-here"))
    assert "- **Needs approval:** Add, rename or archive lists" in text
    assert "| scout-alex | alex | scheduled-worker |" in text


def test_private_scope_is_separate(config):
    private = drive_resources(config, "private:sam")
    assert {r.key for r in private}.isdisjoint(r.key for r in drive_resources(config))
    assert any("Sam" in r.content for r in private)
    with pytest.raises(ConfigError, match="unknown user"):
        drive_resources(config, "private:kim")


def test_parents_come_before_children(config):
    for resources in (drive_resources(config), trello_resources(config)):
        seen = set()
        for res in resources:
            assert res.parent is None or res.parent in seen
            seen.add(res.key)


@pytest.mark.parametrize(
    ("agent", "action", "expected"),
    [
        ("claude-alex", "tasks.write", Decision.ALLOW),
        ("claude-alex", "message.send", Decision.APPROVAL),
        ("claude-alex", "memory.read_other_private", Decision.DENY),
        ("scout-alex", "message.send", Decision.DENY),
    ],
)
def test_policy(config, agent, action, expected):
    assert decide(config, agent, action) is expected
