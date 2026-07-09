"""
Master list of every feature that can be enabled/disabled when creating
a SeedableForum, grouped by category. This is the single source of truth
for the Forum Creator Wizard's feature toggles (see gpt-1.txt, section 10).

Each entry: key -> (default_value, human description)
"""

MASTER_FEATURE_LIST = {
    "access_and_registration": {
        "open_registration": (False, "Anyone can register without an invitation"),
        "invite_only_registration": (True, "Registration requires an invitation"),
        "member_invitations": (False, "Members (not just admins) can invite new people"),
        "admin_only_invitations": (True, "Only admins/moderators can invite"),
        "login_email": (True, "Login via email"),
        "login_whatsapp": (True, "Login via WhatsApp"),
        "login_password": (True, "Login via password"),
        "login_magic_link": (False, "Passwordless magic-link login"),
        "two_factor_auth": (False, "2FA support"),
        "change_login_after_first_access": (True, "Members may change login method after accepting invite"),
    },
    "profile": {
        "public_profile": (True, "Members can have a public profile"),
        "anonymous_profile": (False, "Members can post under an anonymous handle"),
    },
    "content": {
        "comments": (True, "Comments on topics/messages/sources"),
        "uploads": (True, "Members can upload files"),
        "message_editing": (True, "Members can edit their own messages"),
        "message_deletion": (True, "Members can delete their own messages"),
        "pre_moderation": (False, "New content requires moderator approval before publishing"),
        "content_reporting": (True, "Members can report/flag content"),
        "reactions": (False, "Likes/reactions on messages"),
        "polls": (False, "Voting / polls"),
        "tags": (True, "Tagging of topics and sources"),
        "categories": (True, "Category hierarchy"),
        "search": (True, "Full text search"),
        "realtime_chat": (False, "Real-time (live) chat instead of async only"),
    },
    "sources": {
        "source_library": (True, "Uploaded reading material / source library"),
        "source_references_in_chat": (True, "Chat messages can cite sources by ID"),
        "comment_by_excerpt": (True, "Comments can target a specific page/paragraph/timestamp"),
        "document_versioning": (True, "Sources keep revision history"),
    },
    "export_and_data": {
        "individual_export": (True, "Members can export their own data"),
        "full_export": (True, "Admin can export the entire forum as .sfpkg"),
        "account_deletion": (True, "Members can request account removal"),
        "data_download": (True, "Members can download their own data (LGPD/GDPR)"),
    },
    "backup_and_resilience": {
        "auto_backup": (True, "Automatic scheduled backups"),
        "encrypted_backup": (False, "Encrypt backup archives at rest"),
        "auto_reseed": (False, "Automatically reseed on the configured failure triggers"),
    },
    "visibility": {
        "public_landing_page": (False, "Public page describing the forum exists"),
        "private_forum": (True, "Forum content only visible to members"),
        "search_engine_indexing": (False, "Allow search engines to index the forum"),
    },
    "integrations": {
        "rss": (False, "RSS feed of new topics"),
        "public_api": (False, "Public read API"),
        "private_api": (True, "Authenticated API for members/admin tooling"),
        "webhooks": (False, "Outbound webhooks on events"),
        "notifications_email": (True, "Email notifications"),
        "notifications_whatsapp": (False, "WhatsApp notifications"),
        "notifications_push": (False, "Push notifications"),
        "activitypub_federation": (False, "Federate via ActivityPub"),
        "mirroring": (False, "Mirror forum to a secondary server"),
    },
    "administration": {
        "admin_logs": (True, "Administrative action logs"),
        "audit_log": (True, "Full audit trail of changes"),
        "read_only_mode": (False, "Global read-only mode switch"),
        "maintenance_mode": (False, "Maintenance mode switch"),
        "emergency_mode": (False, "Emergency static/offline read-only mode"),
    },
    "presentation": {
        "light_dark_theme": (True, "Light/dark theme toggle"),
        "multi_language": (False, "Multiple UI languages"),
    },
    "legal": {
        "terms_of_use": (True, "Terms of use page"),
        "privacy_policy": (True, "Privacy policy page"),
        "lgpd_consent": (True, "LGPD/GDPR consent flow at signup"),
    },
    "ai": {
        "ai_assistant": (False, "AI assistant enabled"),
        "semantic_search": (False, "Semantic/embedding-based search"),
        "summarize_sources": (False, "AI summarization of sources"),
        "summarize_chats": (False, "AI summarization of chats"),
        "answer_from_sources": (False, "AI Q&A grounded in uploaded sources"),
        "suggest_tags": (False, "AI-suggested tags"),
        "moderation_assist": (False, "AI-assisted moderation"),
    },
}


def default_features() -> dict:
    """Flatten the master list into {feature_key: default_bool}."""
    flat = {}
    for group in MASTER_FEATURE_LIST.values():
        for key, (default, _desc) in group.items():
            flat[key] = default
    return flat


def build_features(overrides: dict | None = None) -> dict:
    """Build a features dict starting from defaults, applying user overrides.

    Unknown keys in `overrides` raise a ValueError so typos are caught early.
    """
    flat = default_features()
    if overrides:
        unknown = set(overrides) - set(flat)
        if unknown:
            raise ValueError(f"Unknown feature key(s): {sorted(unknown)}")
        flat.update(overrides)
    return flat


def describe_features() -> str:
    """Human-readable listing of every feature, grouped, with defaults."""
    lines = []
    for group_name, group in MASTER_FEATURE_LIST.items():
        lines.append(f"\n[{group_name}]")
        for key, (default, desc) in group.items():
            state = "on " if default else "off"
            lines.append(f"  ({state}) {key:32s} - {desc}")
    return "\n".join(lines)
