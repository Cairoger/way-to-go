"""The server can regenerate an invitation code for a retry without storing the code itself."""

import base64
import hmac
import os
import secrets
import tempfile
from pathlib import Path

from .core import fail


def signing_key(db):
    configured = os.getenv("INVITATION_SIGNING_KEY")
    if configured:
        return configured.encode()
    # Keep a private key on disk so restarts do not change earlier invitation codes.
    url = db.get_bind().url
    if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
        directory = Path(url.database).resolve().parent
    else:
        directory = Path.home() / ".waytogo"
    path = directory / ".waytogo-invite.key"
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as staged:
                temporary = Path(staged.name)
                staged.write(secrets.token_bytes(32))
            try:
                # If two requests create a key at once, both will read the first one saved.
                os.link(temporary, path)
            except FileExistsError:
                pass
            finally:
                temporary.unlink(missing_ok=True)
        key = path.read_bytes()
        if len(key) != 32:
            raise ValueError("invalid key length")
        return key
    except (OSError, ValueError):
        fail(503, "INVITE_KEY_UNAVAILABLE", "請維護者設定邀請簽章金鑰後再試。")


# The same invitation ID and signing key always produce the same code.
def reusable_code(db, invitation_id):
    signature = hmac.digest(
        signing_key(db), ("waytogo:invite:v1:" + invitation_id).encode(), "sha256"
    )
    return base64.b32encode(signature).decode()[:14]
