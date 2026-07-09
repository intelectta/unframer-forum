"""SFPkgValidator - checks a .sfpkg package against the SD validation rules."""

import json
import zipfile
from pathlib import Path

from .checksum import sha256_bytes
from .constants import REQUIRED_FILES


class SFPkgValidator:
    def __init__(self, package_path):
        self.package_path = Path(package_path)

    def validate(self):
        errors = []
        warnings = []

        if not self.package_path.exists():
            return False, [f"Package not found: {self.package_path}"], []

        try:
            zf = zipfile.ZipFile(self.package_path, "r")
        except zipfile.BadZipFile:
            return False, ["Package is not a readable ZIP archive"], []

        with zf:
            names = set(zf.namelist())

            for required in REQUIRED_FILES:
                if required not in names:
                    errors.append(f"Missing required file: {required}")

            if errors:
                # Can't safely go further without the required files.
                return False, errors, warnings

            def load(path):
                try:
                    return json.loads(zf.read(path).decode("utf-8"))
                except Exception as e:
                    errors.append(f"Invalid JSON in {path}: {e}")
                    return None

            manifest = load("manifest.json")
            forum = load("forum.json")
            users = load("users.json")
            invitations = load("invitations.json")
            permissions = load("permissions.json")
            sources = load("sources/index.json")
            chats = load("chats/index.json")

            if errors:
                return False, errors, warnings

            # One forum_id, consistent across manifest and forum.json
            forum_id = forum.get("forum_id")
            if not forum_id:
                errors.append("forum.json missing forum_id")
            elif manifest.get("forum_id") != forum_id:
                errors.append("manifest.json forum_id does not match forum.json forum_id")

            # At least one owner/admin
            user_list = users.get("users", [])
            user_ids = {u.get("user_id") for u in user_list}
            has_owner_or_admin = any(u.get("role") in ("owner", "admin") for u in user_list)
            if not has_owner_or_admin:
                errors.append("Package has no owner or admin user")

            # No raw invitation tokens
            for inv in invitations.get("invitations", []):
                if "token" in inv and inv.get("token"):
                    errors.append(f"Invitation {inv.get('invitation_id')} stores a raw token (must be hashed)")
                token_hash = inv.get("token_hash")
                if token_hash and not str(token_hash).startswith("sha256:"):
                    warnings.append(f"Invitation {inv.get('invitation_id')} token_hash has unexpected format")

            # Source ids referenced in chats must exist
            source_ids = {s.get("source_id") for s in sources.get("sources", [])}
            for chat_meta in chats.get("chats", []):
                for src_id in chat_meta.get("referenced_sources", []):
                    if src_id not in source_ids:
                        errors.append(f"Chat {chat_meta.get('chat_id')} references unknown source {src_id}")

                chat_path = chat_meta.get("path")
                if chat_path and chat_path in names:
                    chat_data = load(chat_path)
                    if chat_data:
                        for msg in chat_data.get("messages", []):
                            author = msg.get("author_id")
                            if author and author not in user_ids:
                                warnings.append(
                                    f"Message {msg.get('message_id')} in {chat_path} "
                                    f"references unknown user {author} (may be removed/external)"
                                )
                            for ref in msg.get("references", []):
                                sid = ref.get("source_id")
                                if sid and sid not in source_ids:
                                    errors.append(
                                        f"Message {msg.get('message_id')} references unknown source {sid}"
                                    )
                elif chat_path:
                    errors.append(f"Chat file missing on disk: {chat_path}")

            # Internal source files must exist and match checksum
            for src in sources.get("sources", []):
                if src.get("storage") in ("internal", "hybrid"):
                    path = src.get("path")
                    if not path:
                        errors.append(f"Internal source {src.get('source_id')} has no path")
                    elif path not in names:
                        errors.append(f"Internal source file missing: {path}")
                    else:
                        expected = src.get("checksum")
                        if expected and expected.startswith("sha256:"):
                            actual = "sha256:" + sha256_bytes(zf.read(path))
                            if actual != expected:
                                errors.append(f"Checksum mismatch for source file: {path}")

            # Permissions sanity
            if "roles" not in permissions or not permissions["roles"]:
                errors.append("permissions.json defines no roles")

            # Reseed metadata presence (already required, but validate content)
            if self._exists(zf, "reseed/reseed.json"):
                reseed = load("reseed/reseed.json")
                if reseed and reseed.get("forum_id") != forum_id:
                    errors.append("reseed/reseed.json forum_id does not match forum.json forum_id")

        return (len(errors) == 0), errors, warnings

    @staticmethod
    def _exists(zf, path):
        return path in zf.namelist()
