"""Default JSON payloads used when writing a fresh .sfpkg package."""

from datetime import datetime, timezone

from .constants import DEFAULT_PERMISSIONS


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_manifest(package_id, forum_id, title, created_by, package_type="full"):
    ts = now_iso()
    return {
        "sfpkg_version": "0.1.0",
        "package_id": package_id,
        "forum_id": forum_id,
        "title": title,
        "created_at": ts,
        "updated_at": ts,
        "created_by": created_by,
        "package_type": package_type,
        "compression": "zip",
        "encoding": "utf-8",
        "schema": {
            "manifest": "0.1.0", "forum": "0.1.0", "users": "0.1.0",
            "invitations": "0.1.0", "permissions": "0.1.0", "sources": "0.1.0",
            "chats": "0.1.0", "reseed": "0.1.0",
        },
    }


def default_forum(forum_id, title, description, language, visibility, membership, features):
    return {
        "forum_id": forum_id,
        "title": title,
        "description": description,
        "language": language,
        "visibility": visibility,
        "membership": membership,
        "features": features,
        "created_at": now_iso(),
        "status": "active",
    }


def default_deploy(target_url, platform, host_login_type):
    return {
        "target_mode": "url" if target_url else "unset",
        "target_url": target_url,
        "platform": platform,
        "host_login_type": host_login_type,
        "database": "sqlite",
        "object_storage": "local",
        "reverse_proxy": "none",
        "https": bool(target_url and target_url.startswith("https")),
    }


def default_permissions():
    return {"roles": dict(DEFAULT_PERMISSIONS)}


def default_backup_policy(overrides=None):
    policy = {
        "backup_enabled": True,
        "backup_frequency": "daily",
        "backup_type": "full",
        "retain_last": 14,
        "allow_manual_export": True,
        "allow_admin_download": True,
        "include_uploaded_sources": True,
        "include_user_data": True,
        "include_invitation_data": True,
        "encryption_required": False,
        "destinations": ["local"],
    }
    if overrides:
        policy.update(overrides)
    return policy


def default_reseed(forum_id, overrides=None):
    reseed = {
        "reseed_version": "0.1.0",
        "forum_id": forum_id,
        "minimum_engine_version": "0.1.0",
        "required_services": {
            "database": "sqlite", "file_storage": "local",
            "auth": ["email", "whatsapp_optional"],
        },
        "restore_order": [
            "manifest", "forum", "users", "permissions", "invitations",
            "sources", "chats", "comments", "ai",
        ],
        "failure_triggers": {
            "forum_unreachable": True,
            "database_corruption": True,
            "manual_reseed": True,
        },
        "default_reseed_mode": "local_restore",
        "check_interval_seconds": 300,
        "unreachable_after_failed_checks": 3,
    }
    if overrides:
        reseed.update(overrides)
    return reseed


def default_ai_policy():
    return {
        "ai_enabled": False,
        "semantic_search_enabled": False,
        "allowed_ai_features": {
            "summarize_sources": False, "summarize_chats": False,
            "answer_from_sources": False, "suggest_tags": False,
            "moderation_assist": False,
        },
        "privacy": {
            "allow_external_ai_api": False, "allow_local_ai_model": True,
            "require_source_citation": True,
        },
    }
