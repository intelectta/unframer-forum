"""
Run this to create the forum package if it doesn't exist yet.

    python bootstrap_forum.py

Reads FORUM_TITLE / FORUM_ADMIN_EMAIL / FORUM_ADMIN_PASSWORD /
FORUM_TARGET_URL / FORUM_PACKAGE_PATH from the environment. Safe to
re-run: does nothing if the package already exists.

Note: app.py now calls this same logic automatically on startup, so on
plans without Shell access (e.g. Render's free tier) you don't need to
run this by hand at all - just set the env vars in the dashboard and
deploy/restart the service.
"""

import os

from bootstrap import ensure_forum_exists

PACKAGE_PATH = os.environ.get("FORUM_PACKAGE_PATH", "my_forum.sfpkg")


def main():
    result = ensure_forum_exists(PACKAGE_PATH)

    if not result["created"]:
        if result.get("race_lost"):
            print(f"Package already exists at {result['path']} (created by another process).")
        else:
            print(f"Package already exists at {result['path']}, doing nothing.")
        return

    print(f"Created: {result['path']}")
    print(f"forum_id: {result['forum_id']}")
    print(f"admin_user_id: {result['admin_user_id']}")
    print()

    if result["password_set"]:
        print(f"Admin login ready: {result['admin_email']} / (FORUM_ADMIN_PASSWORD you set)")
    else:
        print("IMPORTANT: FORUM_ADMIN_PASSWORD was not set, so the admin has no password yet.")
        print("Set one now with:")
        print(
            f"  python -c \"from sfpkg.mutator import SFPkgMutator; "
            f"from werkzeug.security import generate_password_hash; "
            f"SFPkgMutator('{PACKAGE_PATH}').set_password('{result['admin_user_id']}', "
            f"generate_password_hash('CHANGE_ME'))\""
        )


if __name__ == "__main__":
    main()
