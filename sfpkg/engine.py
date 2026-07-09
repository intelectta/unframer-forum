"""
ForumEngine - the minimal forum engine: authenticate with invitation data,
then read chats/sources, comment, add sources, and post messages that
reference sources. This is the "member" side; SFPkgMutator/Wizard are the
"admin/creation" side.
"""

import hashlib
from dataclasses import dataclass

from werkzeug.security import check_password_hash, generate_password_hash

from .mutator import SFPkgMutator
from .reader import SFPkgReader


def _hash_token(token: str) -> str:
    return "sha256:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass
class Session:
    user_id: str
    display_name: str
    role: str


class ForumEngine:
    """Wraps a package path; every write goes through SFPkgMutator so the
    checksum/manifest bookkeeping always stays correct."""

    def __init__(self, package_path):
        self.package_path = package_path

    def reader(self) -> SFPkgReader:
        return SFPkgReader(self.package_path)

    # ---- authentication -------------------------------------------------
    def login_with_invitation(self, invitation_id, raw_token, password=None) -> Session:
        """First login: accept the invitation, which creates the user.
        If `password` is given, it becomes the user's login password
        immediately (recommended for a real web login flow)."""
        mutator = SFPkgMutator(self.package_path)
        password_hash = generate_password_hash(password) if password else None
        user_id = mutator.accept_invitation(invitation_id, raw_token, password_hash=password_hash)
        user = next(u for u in self.reader().users() if u["user_id"] == user_id)
        return Session(user_id=user_id, display_name=user["display_name"], role=user["role"])

    def login_with_password(self, email, password) -> Session:
        """Real subsequent logins: email + password, verified against the
        stored hash (set at invite-acceptance time or via set_password)."""
        user = next((u for u in self.reader().users() if u.get("email") == email
                     and u.get("status") == "active"), None)
        if not user or not user.get("password_hash"):
            raise PermissionError("Invalid email or password")
        if not check_password_hash(user["password_hash"], password):
            raise PermissionError("Invalid email or password")
        return Session(user_id=user["user_id"], display_name=user["display_name"], role=user["role"])

    def login_with_email(self, email) -> Session:
        """Identity-only resolution (no password check). Kept for
        scripted/CLI use; web logins should use login_with_password."""
        user = next((u for u in self.reader().users() if u.get("email") == email
                     and u.get("status") == "active"), None)
        if not user:
            raise PermissionError(f"No active user with email {email}")
        return Session(user_id=user["user_id"], display_name=user["display_name"], role=user["role"])

    def set_password(self, session: Session, new_password: str):
        SFPkgMutator(self.package_path).set_password(session.user_id, generate_password_hash(new_password))

    def change_login(self, session: Session, *, new_email=None, new_whatsapp=None):
        SFPkgMutator(self.package_path).change_login(
            session.user_id, new_email=new_email, new_whatsapp=new_whatsapp
        )

    # ---- reading ----------------------------------------------------------
    def list_sources(self):
        return self.reader().sources()

    def list_chats(self):
        return self.reader().chats()

    def read_chat(self, chat_id):
        chat_meta = next((c for c in self.reader().chats() if c["chat_id"] == chat_id), None)
        if not chat_meta:
            raise KeyError(f"Chat not found: {chat_id}")
        return self.reader().chat(chat_meta["path"])

    def read_comments(self, target_type=None, target_id=None):
        comments = self.reader().comments()
        if target_type:
            comments = [c for c in comments if c["target_type"] == target_type]
        if target_id:
            comments = [c for c in comments if c["target_id"] == target_id]
        return comments

    # ---- writing (member actions) ------------------------------------
    def post_message(self, session: Session, chat_id, body, references=None):
        self._require(session, "can_create_chats")  # members who can create chats can post
        return SFPkgMutator(self.package_path).add_message(chat_id, session.user_id, body, references)

    def start_chat(self, session: Session, title):
        self._require(session, "can_create_chats")
        return SFPkgMutator(self.package_path).add_chat(title, session.user_id)

    def add_source(self, session: Session, title, source_type, *, file_bytes=None,
                    filename=None, url=None, tags=None):
        self._require(session, "can_upload_sources")
        return SFPkgMutator(self.package_path).add_source(
            title, source_type, session.user_id, file_bytes=file_bytes,
            filename=filename, url=url, tags=tags,
        )

    def comment(self, session: Session, target_type, target_id, body, references=None):
        self._require(session, "can_comment")
        return SFPkgMutator(self.package_path).add_comment(
            target_type, target_id, session.user_id, body, references
        )

    def invite_member(self, session: Session, name, *, email=None, whatsapp=None, role="member"):
        self._require(session, "can_invite_users")
        return SFPkgMutator(self.package_path).add_invitation(
            recipient_name=name, invited_by=session.user_id, role_on_acceptance=role,
            recipient_email=email, recipient_whatsapp=whatsapp,
        )

    # ---- permission check ------------------------------------------
    def _require(self, session: Session, permission: str):
        perms = self.reader().read_json("permissions.json")["roles"]
        role_perms = perms.get(session.role, {})
        if not role_perms.get(permission, False):
            raise PermissionError(f"Role '{session.role}' lacks permission '{permission}'")
