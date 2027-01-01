"""Fail if a tracked file contains something that looks like private data or a secret.

Prints the location and the kind of match, never the match itself, so CI logs stay clean.
"""

import re
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "email address": re.compile(r"[\w.+-]+@(?!example\.(?:com|org)\b)[\w-]+(?:\.[\w-]+)+"),
    "Google file link": re.compile(r"(?:docs|drive)\.google\.com/\S*/[\w-]{20,}"),
    "Google file id": re.compile(r"(?<![\w-])1[\w-]{32,43}(?![\w-])"),
    "Trello link": re.compile(r"trello\.com/[bc]/\w{8}"),
    "Google token or key": re.compile(r"ya29\.[\w-]{20,}|AIza[\w-]{35}|GOCSPX-[\w-]{20,}"),
    "Trello token": re.compile(r"(?<!\w)ATTA[0-9a-fA-F]{60,}"),
    "API key": re.compile(r"(?<!\w)(?:sk-|gh[pousr]_)[\w-]{20,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}


def scan(text: str) -> list[tuple[int, str]]:
    return [
        (number, kind)
        for number, line in enumerate(text.splitlines(), 1)
        for kind, pattern in PATTERNS.items()
        if pattern.search(line)
    ]


def main() -> int:
    files = subprocess.run(
        ["git", "ls-files", "-z"], capture_output=True, text=True, check=True
    ).stdout.split("\0")
    hits = [
        f"{name}:{number}: {kind}"
        for name in files
        if name and Path(name).is_file()
        for number, kind in scan(Path(name).read_text(encoding="utf-8", errors="replace"))
    ]
    print("\n".join(hits) or "No private data found.")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
