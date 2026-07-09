"""
Shared "create the forum if it doesn't exist yet" logic.

Used by:
  - bootstrap_forum.py (manual, via Shell - Starter plan or local dev)
  - app.py (automatic, at process startup - needed on the free plan,
    which has no Shell access to run bootstrap_forum.py by hand)

Reads FORUM_TITLE / FORUM_ADMIN_EMAIL / FORUM_ADMIN_PASSWORD /
FORUM_TARGET_URL from the environment. If FORUM_ADMIN_PASSWORD is set,
the admin account gets that password immediately - no shell step needed.
"""

import os
from pathlib import Path

from werkzeug.security import generate_password_hash

from sfpkg.mutator import SFPkgMutator
from sfpkg.writer import SFPkgWriter


def ensure_forum_exists(package_path: str) -> dict:
    """Create the package (with a ready-to-use admin) if it's missing.
    Safe to call on every process start - does nothing if the file
    already exists. Returns a small status dict for logging."""

    path = Path(package_path)
    if path.exists():
        return {"created": False, "path": str(path)}

    title = os.environ.get("FORUM_TITLE", "unFramer_Forum")
    admin_email = os.environ.get("FORUM_ADMIN_EMAIL", "admin@example.com")
    admin_password = os.environ.get("FORUM_ADMIN_PASSWORD")
    target_url = os.environ.get("FORUM_TARGET_URL", "https://forum.unframer.org")

    path.parent.mkdir(parents=True, exist_ok=True)

    writer = SFPkgWriter(
        title=title,
        admin_email=admin_email,
        target_url=target_url,
        platform="sd_flask_render",
    )

    try:
        written = writer.write(path)
    except FileExistsError:
        # Another worker process won the race and created it first - fine.
        return {"created": False, "path": str(path), "race_lost": True}

    if admin_password:
        SFPkgMutator(str(written)).set_password(
            writer.admin_user_id, generate_password_hash(admin_password)
        )
        password_set = True
    else:
        password_set = False

    return {
        "created": True,
        "path": str(written),
        "forum_id": writer.forum_id,
        "admin_user_id": writer.admin_user_id,
        "admin_email": admin_email,
        "password_set": password_set,
    }
