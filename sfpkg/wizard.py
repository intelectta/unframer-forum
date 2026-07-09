"""
ForumCreatorWizard - the "config/creation app" from the SD spec.

Takes one config dict covering everything gpt-1.txt section 1 (APP CRIADOR)
asks for: host target/platform/login, invite list, title, forum size
(closed/open), public/private nature, autobackup config, reseed triggers,
and the full feature toggle list. Produces a ready .sfpkg with invitations
already generated (tokens returned, never stored).

Example config: see ForumCreatorWizard.example_config()
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from .features import build_features
from .mutator import SFPkgMutator
from .writer import SFPkgWriter


@dataclass
class InviteEntry:
    name: str
    email: str | None = None
    whatsapp: str | None = None
    role: str = "member"


@dataclass
class WizardResult:
    package_path: Path
    forum_id: str
    admin_user_id: str
    invitations: list  # list of dicts: {invitation_id, name, email, whatsapp, role, raw_token}


class ForumCreatorWizard:
    """
    config keys:
      title (str, required)
      description (str)
      admin_email (str, required)
      admin_display_name (str)
      admin_whatsapp (str)
      language (str, default "en")

      # host / deploy target
      target_url (str)
      platform (str)              e.g. "discourse" | "nodebb" | "matrix" | "sd_native" | "static"
      host_login_type (str)       e.g. "api_key" | "password" | "ssh_token" | "oauth"

      # size / access
      membership_mode (str)       "closed" | "invite_expandable" | "open_request" | "open"
      invitation_control (str)    "admin_only" | "admin_and_moderators" | "members_allowed" | "disabled"
      allow_member_invites (bool)

      # visibility
      public_view (bool)          public can read
      listed (bool)                listed in a public directory

      # invite list
      invite_list (list[dict])    [{"name":..., "email":..., "whatsapp":..., "role":...}, ...]

      # features: dict of overrides against sd.features.default_features()
      feature_overrides (dict)

      # backup
      backup_overrides (dict)     e.g. {"backup_frequency": "daily", "destinations": ["local","s3"]}

      # reseed
      reseed_overrides (dict)     e.g. {"failure_triggers": {...}, "default_reseed_mode": "..."}
    """

    REQUIRED_KEYS = ["title", "admin_email"]

    def __init__(self, config: dict):
        missing = [k for k in self.REQUIRED_KEYS if not config.get(k)]
        if missing:
            raise ValueError(f"Missing required wizard config key(s): {missing}")
        self.config = config

    @staticmethod
    def example_config() -> dict:
        return {
            "title": "Ethics Reading Circle",
            "description": "A private forum for reading, discussion, and source sharing.",
            "admin_email": "admin@example.com",
            "admin_display_name": "Forum Admin",
            "language": "en",
            "target_url": "https://forum.example.org",
            "platform": "sd_native",
            "host_login_type": "api_key",
            "membership_mode": "closed",
            "invitation_control": "admin_only",
            "allow_member_invites": False,
            "public_view": False,
            "listed": False,
            "invite_list": [
                {"name": "John Example", "email": "john@example.com", "role": "member"},
                {"name": "Maria Silva", "whatsapp": "+5551888888888", "role": "member"},
            ],
            "feature_overrides": {
                "comments": True,
                "source_library": True,
                "auto_backup": True,
            },
            "backup_overrides": {"backup_frequency": "daily", "retain_last": 14},
            "reseed_overrides": {
                "failure_triggers": {
                    "forum_unreachable": True,
                    "database_corruption": True,
                    "manual_reseed": True,
                },
                "default_reseed_mode": "local_restore",
            },
        }

    def validate_config(self):
        """Raise ValueError on obviously bad config before touching disk."""
        c = self.config
        for entry in c.get("invite_list", []):
            if not entry.get("name"):
                raise ValueError(f"Invite entry missing name: {entry}")
            if not entry.get("email") and not entry.get("whatsapp"):
                raise ValueError(f"Invite entry for '{entry.get('name')}' needs email or whatsapp")
        # will raise on unknown feature keys
        build_features(c.get("feature_overrides"))

    def create(self, output_path) -> WizardResult:
        """Create the .sfpkg and generate invitations for everyone in invite_list."""
        self.validate_config()
        c = self.config

        writer = SFPkgWriter(
            title=c["title"],
            admin_email=c["admin_email"],
            admin_display_name=c.get("admin_display_name", "Forum Admin"),
            admin_whatsapp=c.get("admin_whatsapp"),
            description=c.get("description", ""),
            language=c.get("language", "en"),
            target_url=c.get("target_url"),
            platform=c.get("platform", "sd_native"),
            host_login_type=c.get("host_login_type", "api_key"),
            membership_mode=c.get("membership_mode", "closed"),
            invitation_control=c.get("invitation_control", "admin_only"),
            allow_member_invites=c.get("allow_member_invites", False),
            public_view=c.get("public_view", False),
            listed=c.get("listed", False),
            feature_overrides=c.get("feature_overrides"),
            backup_overrides=c.get("backup_overrides"),
            reseed_overrides=c.get("reseed_overrides"),
        )
        package_path = writer.write(output_path)

        mutator = SFPkgMutator(package_path)
        invitations = []
        for entry in c.get("invite_list", []):
            invitation_id, raw_token = mutator.add_invitation(
                recipient_name=entry["name"],
                invited_by=writer.admin_user_id,
                role_on_acceptance=entry.get("role", "member"),
                recipient_email=entry.get("email"),
                recipient_whatsapp=entry.get("whatsapp"),
            )
            invitations.append({
                "invitation_id": invitation_id,
                "name": entry["name"],
                "email": entry.get("email"),
                "whatsapp": entry.get("whatsapp"),
                "role": entry.get("role", "member"),
                "raw_token": raw_token,
            })

        return WizardResult(
            package_path=package_path,
            forum_id=writer.forum_id,
            admin_user_id=writer.admin_user_id,
            invitations=invitations,
        )

    @classmethod
    def from_json_file(cls, path):
        with open(path, "r", encoding="utf-8") as fh:
            return cls(json.load(fh))
