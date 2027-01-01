import shutil
from pathlib import Path

import pytest

from acac.config import load

REPO = Path(__file__).parent.parent


@pytest.fixture
def root(tmp_path):
    """A copy of the repository's own configuration, safe to edit."""
    for name in ("config", "templates"):
        shutil.copytree(REPO / name, tmp_path / name)
    return tmp_path


@pytest.fixture
def config(root):
    return load(root)


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
