import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from check_private_data import scan  # noqa: E402


# Built from parts, so that the scan does not flag this file.
@pytest.mark.parametrize(
    "text",
    [
        "write to someone" + "@" + "mail.test",
        "https://docs.google.com/" + "document/d/" + "a" * 30,
        "file: 1" + "aB3" * 14,
        "https://trello.com/" + "b/abcd1234",
        "token = ATTA" + "0f" * 32,
    ],
)
def test_private_data_is_found(text):
    assert scan(text)


def test_ordinary_text_passes():
    assert not scan("Contact user@example.com. uses: actions/checkout@v4. Hash 0f3a9c.")
