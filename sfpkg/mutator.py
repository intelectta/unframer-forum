"""SFPkgMutator - mutation operations on an existing .sfpkg package.

Every operation loads the package, edits it in memory, rebuilds checksums,
and writes it back in place (or to a new output path if given).
"""

import hashlib
import secrets
import uuid
from pathlib import Path

from ._editing import (
    get_json, load_package_files, rebuild_checksums, save_in_place,
    set_json, touch_manifest,
)
from .schemas import now_iso


def _hash_token(token: str) -> str:
    return "sha256:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


class SFPkgMutator:
    def __init__(self, package_path):
        self.package_path = Path(package_path)
        self.files = load_package_files(self.package_path)
        self._ensure_not_locked()

    def _ensure_not_locked(self):
        manifest = get_json(self.files, "manifest.json")
        if manifest.get("package_state") == "locked":
            raise RuntimeError(
                "Package is locked and cannot be mutated. "
                "Create a new draft (fork) instead."
            )

    # ---- persistence -----------------------------------------------
    def _finalize(self, output_path=None):
        touch_manifest(self.files)
        rebuild_checksums(self.files)
        if output_path:
            from ._editing import write_package_files
            return write_package_files(self.files, output_path)
        save_in_place(self.files, self.package_path)
        return self.package_path

    # ---- users --------------------------------------------------------
    def add_user(self, display_name, email=None, whatsapp=None, role="member",
                 status="active", password_hash=None, output_path=None):
        users = get_json(self.files, "users.json")
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        users["users"].append({
            "user_id": user_id,
            "display_name": display_name,
            "email": email,
            "whatsapp": whatsapp,
            "role": role,
            "status": status,
            "password_hash": password_hash,
            "login": {
                "initial_login_method": "email_invitation" if email else "whatsapp_invitation",
                "can_change_login": True,
                "current_login_methods": [m for m in ["email" if email else None,
                                                        "whatsapp" if whatsapp else None] if m],
            },
            "created_at": now_iso(),
        })
        set_json(self.files, "users.json", users)
        self._finalize(output_path)
        return user_id

    def set_password(self, user_id, password_hash, output_path=None):
        users = get_json(self.files, "users.json")
        for u in users["users"]:
            if u["user_id"] == user_id:
                u["password_hash"] = password_hash
                break
        else:
            raise KeyError(f"User not found: {user_id}")
        set_json(self.files, "users.json", users)
        self._finalize(output_path)

    def change_login(self, user_id, *, new_email=None, new_whatsapp=None, output_path=None):
        users = get_json(self.files, "users.json")
        found = False
        for u in users["users"]:
            if u["user_id"] == user_id:
                if not u.get("login", {}).get("can_change_login", True):
                    raise PermissionError(f"User {user_id} is not allowed to change login")
                if new_email:
                    u["email"] = new_email
                    u.setdefault("login", {}).setdefault("current_login_methods", [])
                    if "email" not in u["login"]["current_login_methods"]:
                        u["login"]["current_login_methods"].append("email")
                if new_whatsapp:
                    u["whatsapp"] = new_whatsapp
                    u.setdefault("login", {}).setdefault("current_login_methods", [])
                    if "whatsapp" not in u["login"]["current_login_methods"]:
                        u["login"]["current_login_methods"].append("whatsapp")
                found = True
                break
        if not found:
            raise KeyError(f"User not found: {user_id}")
        set_json(self.files, "users.json", users)
        self._finalize(output_path)

    # ---- invitations ----------------------------------------------------
    def add_invitation(self, recipient_name, invited_by, role_on_acceptance="member",
                        recipient_email=None, recipient_whatsapp=None,
                        expires_days=30, output_path=None):
        invitations = get_json(self.files, "invitations.json")
        invitation_id = f"inv_{uuid.uuid4().hex[:12]}"
        raw_token = secrets.token_urlsafe(24)
        from datetime import datetime, timedelta, timezone
        expires_at = (datetime.now(timezone.utc) + timedelta(days=expires_days)).isoformat()

        invitations["invitations"].append({
            "invitation_id": invitation_id,
            "forum_id": get_json(self.files, "forum.json")["forum_id"],
            "recipient_name": recipient_name,
            "recipient_email": recipient_email,
            "recipient_whatsapp": recipient_whatsapp,
            "invited_by": invited_by,
            "role_on_acceptance": role_on_acceptance,
            "status": "pending",
            "token_hash": _hash_token(raw_token),
            "expires_at": expires_at,
            "created_at": now_iso(),
            "accepted_at": None,
        })
        set_json(self.files, "invitations.json", invitations)
        self._finalize(output_path)
        # raw_token is returned ONLY here, to be sent by email/WA; never stored.
        return invitation_id, raw_token

    def accept_invitation(self, invitation_id, raw_token, password_hash=None, output_path=None):
        invitations = get_json(self.files, "invitations.json")
        target = None
        for inv in invitations["invitations"]:
            if inv["invitation_id"] == invitation_id:
                target = inv
                break
        if target is None:
            raise KeyError(f"Invitation not found: {invitation_id}")
        if target["status"] != "pending":
            raise ValueError(f"Invitation {invitation_id} is not pending (status={target['status']})")
        if _hash_token(raw_token) != target["token_hash"]:
            raise PermissionError("Invalid invitation token")

        from datetime import datetime, timezone
        if target.get("expires_at") and datetime.fromisoformat(target["expires_at"]) < datetime.now(timezone.utc):
            target["status"] = "expired"
            set_json(self.files, "invitations.json", invitations)
            self._finalize(output_path)
            raise ValueError(f"Invitation {invitation_id} has expired")

        target["status"] = "accepted"
        target["accepted_at"] = now_iso()
        set_json(self.files, "invitations.json", invitations)

        user_id = self.add_user(
            display_name=target["recipient_name"],
            email=target.get("recipient_email"),
            whatsapp=target.get("recipient_whatsapp"),
            role=target["role_on_acceptance"],
            status="active",
            password_hash=password_hash,
        )
        return user_id

    def revoke_invitation(self, invitation_id, output_path=None):
        invitations = get_json(self.files, "invitations.json")
        for inv in invitations["invitations"]:
            if inv["invitation_id"] == invitation_id:
                inv["status"] = "revoked"
                break
        else:
            raise KeyError(f"Invitation not found: {invitation_id}")
        set_json(self.files, "invitations.json", invitations)
        self._finalize(output_path)

    # ---- chats & messages -------------------------------------------
    def add_chat(self, title, created_by, output_path=None):
        chats_index = get_json(self.files, "chats/index.json")
        chat_id = f"chat_{uuid.uuid4().hex[:12]}"
        path = f"chats/{chat_id}.json"
        ts = now_iso()

        chats_index["chats"].append({
            "chat_id": chat_id, "title": title, "created_by": created_by,
            "created_at": ts, "updated_at": ts, "visibility": "members",
            "path": path, "referenced_sources": [],
        })
        set_json(self.files, "chats/index.json", chats_index)
        set_json(self.files, path, {
            "chat_id": chat_id, "title": title, "created_by": created_by,
            "created_at": ts, "messages": [],
        })
        self._finalize(output_path)
        return chat_id

    def add_message(self, chat_id, author_id, body, references=None, output_path=None):
        chats_index = get_json(self.files, "chats/index.json")
        chat_meta = next((c for c in chats_index["chats"] if c["chat_id"] == chat_id), None)
        if chat_meta is None:
            raise KeyError(f"Chat not found: {chat_id}")

        source_ids = {s["source_id"] for s in get_json(self.files, "sources/index.json")["sources"]}
        references = references or []
        for ref in references:
            if ref.get("source_id") not in source_ids:
                raise KeyError(f"Referenced source not found: {ref.get('source_id')}")

        chat_data = get_json(self.files, chat_meta["path"])
        message_id = f"msg_{uuid.uuid4().hex[:12]}"
        chat_data["messages"].append({
            "message_id": message_id, "author_id": author_id,
            "created_at": now_iso(), "body": body,
            "references": references, "edited": False, "deleted": False,
        })
        set_json(self.files, chat_meta["path"], chat_data)

        chat_meta["updated_at"] = now_iso()
        for ref in references:
            sid = ref["source_id"]
            if sid not in chat_meta["referenced_sources"]:
                chat_meta["referenced_sources"].append(sid)
        set_json(self.files, "chats/index.json", chats_index)

        self._finalize(output_path)
        return message_id

    # ---- sources ------------------------------------------------------
    def add_source(self, title, source_type, uploaded_by, *, file_bytes=None,
                    filename=None, url=None, tags=None, visibility="members",
                    output_path=None):
        import hashlib as _hashlib
        sources_index = get_json(self.files, "sources/index.json")
        source_id = f"source_{uuid.uuid4().hex[:12]}"

        if file_bytes is not None:
            if not filename:
                filename = f"{source_id}.bin"
            path = f"sources/files/{source_id}_{filename}"
            self.files[path] = file_bytes
            storage = "internal"
            checksum = "sha256:" + _hashlib.sha256(file_bytes).hexdigest()
        else:
            path = None
            storage = "external"
            checksum = None

        sources_index["sources"].append({
            "source_id": source_id, "title": title, "type": source_type,
            "storage": storage, "path": path, "url": url,
            "uploaded_by": uploaded_by, "created_at": now_iso(),
            "visibility": visibility, "checksum": checksum, "tags": tags or [],
        })
        set_json(self.files, "sources/index.json", sources_index)
        self._finalize(output_path)
        return source_id

    # ---- comments -------------------------------------------------------
    def add_comment(self, target_type, target_id, author_id, body, references=None,
                     output_path=None):
        path = "comments/index.json"
        comments = get_json(self.files, path) if path in self.files else {"comments": []}
        comment_id = f"comment_{uuid.uuid4().hex[:12]}"
        comments["comments"].append({
            "comment_id": comment_id, "target_type": target_type, "target_id": target_id,
            "author_id": author_id, "created_at": now_iso(), "body": body,
            "references": references or [], "edited": False, "deleted": False,
        })
        set_json(self.files, path, comments)
        self._finalize(output_path)
        return comment_id
