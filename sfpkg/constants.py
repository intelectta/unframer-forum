"""Constants shared across the sfpkg package."""

SFPKG_VERSION = "0.1.0"

REQUIRED_FILES = [
    "manifest.json",
    "forum.json",
    "users.json",
    "invitations.json",
    "permissions.json",
    "sources/index.json",
    "chats/index.json",
    "reseed/reseed.json",
    "integrity/checksums.json",
]

OPTIONAL_FILES = [
    "backup/backup_policy.json",
    "ai/ai_policy.json",
    "ai/embeddings_manifest.json",
    "reseed/deployment_targets.json",
    "integrity/signature.json",
    "comments/index.json",
]

PACKAGE_TYPES = ["full", "backup", "delta", "template", "export"]

MEMBERSHIP_MODES = [
    "closed",             # only invited users
    "invite_expandable",  # invited users plus new invitations
    "open_request",       # outsiders may request access
    "open",                # public signup allowed
]

INVITATION_CONTROL = [
    "admin_only",
    "admin_and_moderators",
    "members_allowed",
    "disabled",
]

USER_STATUSES = ["invited", "active", "suspended", "removed", "pending"]
INVITATION_STATUSES = ["pending", "accepted", "expired", "revoked", "failed"]

BUILT_IN_ROLES = ["owner", "admin", "moderator", "member", "reader", "guest"]

DEFAULT_PERMISSIONS = {
    "owner": {
        "can_manage_forum": True, "can_invite_users": True, "can_remove_users": True,
        "can_upload_sources": True, "can_delete_sources": True, "can_create_chats": True,
        "can_comment": True, "can_export_package": True, "can_reseed": True,
    },
    "admin": {
        "can_manage_forum": True, "can_invite_users": True, "can_remove_users": True,
        "can_upload_sources": True, "can_delete_sources": True, "can_create_chats": True,
        "can_comment": True, "can_export_package": True, "can_reseed": True,
    },
    "moderator": {
        "can_manage_forum": False, "can_invite_users": True, "can_remove_users": False,
        "can_upload_sources": True, "can_delete_sources": False, "can_create_chats": True,
        "can_comment": True, "can_export_package": False, "can_reseed": False,
    },
    "member": {
        "can_manage_forum": False, "can_invite_users": False, "can_remove_users": False,
        "can_upload_sources": True, "can_delete_sources": False, "can_create_chats": True,
        "can_comment": True, "can_export_package": False, "can_reseed": False,
    },
    "reader": {
        "can_manage_forum": False, "can_invite_users": False, "can_remove_users": False,
        "can_upload_sources": False, "can_delete_sources": False, "can_create_chats": False,
        "can_comment": False, "can_export_package": False, "can_reseed": False,
    },
    "guest": {
        "can_manage_forum": False, "can_invite_users": False, "can_remove_users": False,
        "can_upload_sources": False, "can_delete_sources": False, "can_create_chats": False,
        "can_comment": False, "can_export_package": False, "can_reseed": False,
    },
}
