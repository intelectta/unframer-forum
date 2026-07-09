"""SFPkgWriter - creates a brand new, minimal-valid .sfpkg package."""

import json
import uuid
import zipfile
from pathlib import Path

from . import schemas
from .checksum import checksum_entry
from .features import build_features


def json_bytes(data) -> bytes:
    return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")


class SFPkgWriter:
    """Builds a new forum package in memory, then writes it as a .sfpkg zip."""

    def __init__(
        self,
        title: str,
        admin_email: str,
        *,
        admin_display_name: str = "Forum Admin",
        admin_whatsapp: str | None = None,
        description: str = "",
        language: str = "en",
        target_url: str | None = None,
        platform: str = "sd_native",
        host_login_type: str = "api_key",
        membership_mode: str = "closed",
        invitation_control: str = "admin_only",
        allow_member_invites: bool = False,
        public_view: bool = False,
        listed: bool = False,
        feature_overrides: dict | None = None,
        backup_overrides: dict | None = None,
        reseed_overrides: dict | None = None,
    ):
        self.title = title
        self.admin_email = admin_email
        self.admin_display_name = admin_display_name
        self.admin_whatsapp = admin_whatsapp
        self.description = description
        self.language = language
        self.target_url = target_url
        self.platform = platform
        self.host_login_type = host_login_type
        self.membership_mode = membership_mode
        self.invitation_control = invitation_control
        self.allow_member_invites = allow_member_invites
        self.public_view = public_view
        self.listed = listed
        self.features = build_features(feature_overrides)
        self.backup_overrides = backup_overrides
        self.reseed_overrides = reseed_overrides

        self.forum_id = f"forum_{uuid.uuid4().hex[:12]}"
        self.package_id = f"sf_{uuid.uuid4().hex[:16]}"
        self.admin_user_id = f"user_{uuid.uuid4().hex[:12]}"

        self.files: dict[str, bytes] = {}

    def _build_files(self):
        f = self.files

        visibility = {
            "public_view": self.public_view,
            "listed": self.listed,
            "search_engine_indexing": self.features.get("search_engine_indexing", False),
        }
        membership = {
            "mode": self.membership_mode,
            "new_invitations": self.invitation_control,
            "allow_member_invites": self.allow_member_invites,
            "allow_external_signup": self.membership_mode == "open",
        }

        forum = schemas.default_forum(
            self.forum_id, self.title, self.description, self.language,
            visibility, membership, self.features,
        )
        f["forum.json"] = json_bytes(forum)

        f["manifest.json"] = json_bytes(
            schemas.default_manifest(self.package_id, self.forum_id, self.title, self.admin_email)
        )

        users = {
            "users": [{
                "user_id": self.admin_user_id,
                "display_name": self.admin_display_name,
                "email": self.admin_email,
                "whatsapp": self.admin_whatsapp,
                "role": "owner",
                "status": "active",
                "login": {
                    "initial_login_method": "email_invitation",
                    "can_change_login": True,
                    "current_login_methods": ["email"],
                },
                "created_at": schemas.now_iso(),
            }]
        }
        f["users.json"] = json_bytes(users)

        f["invitations.json"] = json_bytes({"invitations": []})
        f["permissions.json"] = json_bytes(schemas.default_permissions())
        f["sources/index.json"] = json_bytes({"sources": []})
        f["chats/index.json"] = json_bytes({"chats": []})
        f["comments/index.json"] = json_bytes({"comments": []})

        f["reseed/reseed.json"] = json_bytes(
            schemas.default_reseed(self.forum_id, self.reseed_overrides)
        )
        f["reseed/deployment_targets.json"] = json_bytes({"targets": []})

        f["backup/backup_policy.json"] = json_bytes(
            schemas.default_backup_policy(self.backup_overrides)
        )

        f["ai/ai_policy.json"] = json_bytes(schemas.default_ai_policy())
        f["ai/embeddings_manifest.json"] = json_bytes({"embeddings": []})

        f["deploy.json"] = json_bytes(
            schemas.default_deploy(self.target_url, self.platform, self.host_login_type)
        )

        f["integrity/signature.json"] = json_bytes({
            "signed": False, "signature_type": None,
            "public_key_id": None, "signature": None, "signed_at": None,
        })

        # checksums computed last, over everything else
        entries = [checksum_entry(p, c) for p, c in sorted(f.items())]
        f["integrity/checksums.json"] = json_bytes({
            "algorithm": "sha256", "files": entries, "generated_at": schemas.now_iso(),
        })

    def write(self, output_path) -> Path:
        self._build_files()

        output_path = Path(output_path)
        if output_path.suffix != ".sfpkg":
            output_path = output_path.with_suffix(".sfpkg")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if output_path.exists():
            raise FileExistsError(f"Package already exists: {output_path}")

        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path, content in sorted(self.files.items()):
                zf.writestr(path, content)

        return output_path
