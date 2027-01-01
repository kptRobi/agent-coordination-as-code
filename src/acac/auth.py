"""Google sign-in. The refresh token stays outside the repository, readable by the user only."""

from __future__ import annotations

import os
from pathlib import Path

from .backends import BackendError

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def token_path(profile: str) -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "acac" / f"{profile.replace(':', '-')}.token.json"


def _save(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(content)


def login(client_secret: Path, profile: str) -> Path:
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise BackendError("Install the Google extra: pip install -e '.[google]'") from None
    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES)
    path = token_path(profile)
    _save(path, flow.run_local_server(port=0).to_json())
    return path


def access_token(profile: str) -> str:
    path = token_path(profile)
    if not path.exists():
        raise BackendError(f"Not signed in for {profile}. Run: acac login --scope {profile}")
    try:
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError:
        raise BackendError("Install the Google extra: pip install -e '.[google]'") from None
    credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
    if not credentials.valid:
        try:
            credentials.refresh(Request())
        except GoogleAuthError:
            raise BackendError(f"Sign-in expired. Run: acac login --scope {profile}") from None
        _save(path, credentials.to_json())
    return credentials.token
