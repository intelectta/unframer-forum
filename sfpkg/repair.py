"""SFPkgRepair - attempt safe, limited repairs on a damaged .sfpkg package.

Never invents missing forum content (users, sources, messages). Only fixes
structural/derivable issues: checksums, empty indexes, orphan chat files,
missing reseed metadata.
"""

import zipfile
from pathlib import Path

from ._editing import get_json, json_bytes, rebuild_checksums, set_json, touch_manifest, write_package_files
from .constants import DEFAULT_PERMISSIONS, REQUIRED_FILES
from .schemas import default_reseed, now_iso
from .validator import SFPkgValidator


class SFPkgRepair:
    def __init__(self, package_path):
        self.package_path = Path(package_path)
        self.repairs = []
        self.unrepairable = []
        self.warnings = []

    def _load(self):
        files = {}
        with zipfile.ZipFile(self.package_path, "r") as zf:
            for name in zf.namelist():
                files[name] = zf.read(name)
        return files

    def _safe_get(self, files, path):
        try:
            return get_json(files, path)
        except Exception as e:
            self.unrepairable.append(f"Unreadable JSON file: {path}: {e}")
            return None

    def _create_missing_empty_indexes(self, files):
        defaults = {
            "invitations.json": {"invitations": []},
            "sources/index.json": {"sources": []},
            "chats/index.json": {"chats": []},
            "comments/index.json": {"comments": []},
            "permissions.json": {"roles": dict(DEFAULT_PERMISSIONS)},
        }
        for path, data in defaults.items():
            if path not in files:
                files[path] = json_bytes(data)
                self.repairs.append(f"Created missing {path}")

    def _repair_reseed_if_missing(self, files):
        if "reseed/reseed.json" in files:
            return
        manifest = self._safe_get(files, "manifest.json")
        if manifest is None:
            self.unrepairable.append("Cannot recreate reseed/reseed.json: manifest.json unreadable")
            return
        forum_id = manifest.get("forum_id")
        if not forum_id:
            self.unrepairable.append("Cannot recreate reseed/reseed.json: manifest.json has no forum_id")
            return
        files["reseed/reseed.json"] = json_bytes(default_reseed(forum_id))
        self.repairs.append("Created missing reseed/reseed.json")

    def _repair_chat_index(self, files):
        if "chats/index.json" not in files:
            return
        chats_index = self._safe_get(files, "chats/index.json")
        if chats_index is None:
            return
        existing = {c.get("path") for c in chats_index.get("chats", [])}
        added = 0
        for path in sorted(files.keys()):
            if not (path.startswith("chats/") and path.endswith(".json")) or path == "chats/index.json":
                continue
            if path in existing:
                continue
            chat_file = self._safe_get(files, path)
            if chat_file is None:
                continue
            chat_id, title, created_by = chat_file.get("chat_id"), chat_file.get("title"), chat_file.get("created_by")
            if not (chat_id and title and created_by):
                self.unrepairable.append(f"Cannot index chat file, missing fields: {path}")
                continue
            created_at = chat_file.get("created_at") or now_iso()
            referenced = []
            for m in chat_file.get("messages", []):
                for ref in m.get("references", []):
                    sid = ref.get("source_id")
                    if sid and sid not in referenced:
                        referenced.append(sid)
            chats_index.setdefault("chats", []).append({
                "chat_id": chat_id, "title": title, "created_by": created_by,
                "created_at": created_at, "updated_at": created_at,
                "visibility": "members", "path": path, "referenced_sources": referenced,
            })
            added += 1
        if added:
            set_json(files, "chats/index.json", chats_index)
            self.repairs.append(f"Added {added} orphan chat file(s) to chats/index.json")

    def _detect_missing_required(self, files):
        for req in REQUIRED_FILES:
            if req not in files:
                self.unrepairable.append(f"Missing required file: {req}")

    def _detect_missing_sources(self, files):
        if "sources/index.json" not in files:
            return
        idx = self._safe_get(files, "sources/index.json")
        if idx is None:
            return
        for src in idx.get("sources", []):
            if src.get("storage") in ("internal", "hybrid"):
                path = src.get("path")
                if not path:
                    self.unrepairable.append(f"Internal source {src.get('source_id')} has no path")
                elif path not in files:
                    self.unrepairable.append(f"Internal source file missing: {path}")

    def repair(self, output_path, force=False):
        if not self.package_path.exists():
            raise FileNotFoundError(f"Package not found: {self.package_path}")
        try:
            files = self._load()
        except zipfile.BadZipFile:
            raise RuntimeError("Package is not a readable ZIP archive")

        if force:
            self._create_missing_empty_indexes(files)
            self._repair_reseed_if_missing(files)

        self._repair_chat_index(files)
        self._detect_missing_sources(files)
        touch_manifest(files)
        rebuild_checksums(files)

        if not force:
            self._detect_missing_required(files)

        repaired_path = write_package_files(files, output_path)

        is_valid, validation_errors, validation_warnings = SFPkgValidator(repaired_path).validate()
        self.warnings.extend(validation_warnings)
        if not is_valid:
            self.unrepairable.extend(validation_errors)

        return {
            "output": repaired_path, "valid": is_valid,
            "repairs": self.repairs, "warnings": self.warnings, "unrepairable": self.unrepairable,
        }
