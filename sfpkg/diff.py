"""SFPkgDiff - compare two .sfpkg packages (backup audit, delta planning)."""

import json
import zipfile
from pathlib import Path

from .validator import SFPkgValidator

IGNORED_DEFAULT_PATHS = {"integrity/checksums.json"}
IGNORED_DEFAULT_FIELDS = {"updated_at", "generated_at"}


def _read_json_from_zip(zf, path):
    with zf.open(path) as f:
        return json.loads(f.read().decode("utf-8"))


def _safe_json_load_bytes(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def _strip_ignored_fields(value):
    if isinstance(value, dict):
        return {k: _strip_ignored_fields(v) for k, v in value.items() if k not in IGNORED_DEFAULT_FIELDS}
    if isinstance(value, list):
        return [_strip_ignored_fields(item) for item in value]
    return value


class SFPkgDiff:
    def __init__(self, old_package, new_package):
        self.old_package = Path(old_package)
        self.new_package = Path(new_package)

    def _validate_package(self, package_path):
        is_valid, errors, warnings = SFPkgValidator(package_path).validate()
        if not is_valid:
            raise RuntimeError(f"Package is invalid: {package_path}\n" + "\n".join(errors))
        return warnings

    def compare(self, details=False):
        old_warnings = self._validate_package(self.old_package)
        new_warnings = self._validate_package(self.new_package)

        result = {
            "old_package": str(self.old_package), "new_package": str(self.new_package),
            "warnings": {"old": old_warnings, "new": new_warnings},
            "files": {"added": [], "removed": [], "changed": [], "unchanged": []},
            "summary": {
                "users_added": 0, "users_removed": 0,
                "sources_added": 0, "sources_removed": 0,
                "chats_added": 0, "chats_removed": 0,
                "messages_added": 0, "messages_removed": 0,
            },
            "details": {},
        }

        with zipfile.ZipFile(self.old_package, "r") as old_zf, \
             zipfile.ZipFile(self.new_package, "r") as new_zf:

            old_files, new_files = set(old_zf.namelist()), set(new_zf.namelist())
            ignored = IGNORED_DEFAULT_PATHS

            result["files"]["added"] = sorted((new_files - old_files) - ignored)
            result["files"]["removed"] = sorted((old_files - new_files) - ignored)

            common_files = sorted((old_files & new_files) - ignored)
            for path in common_files:
                old_raw, new_raw = old_zf.read(path), new_zf.read(path)
                old_json, new_json = _safe_json_load_bytes(old_raw), _safe_json_load_bytes(new_raw)

                if old_json is not None and new_json is not None:
                    old_cmp, new_cmp = _strip_ignored_fields(old_json), _strip_ignored_fields(new_json)
                    if old_cmp == new_cmp:
                        result["files"]["unchanged"].append(path)
                    else:
                        result["files"]["changed"].append(path)
                        if details:
                            result["details"][path] = {"old": old_cmp, "new": new_cmp}
                else:
                    if old_raw == new_raw:
                        result["files"]["unchanged"].append(path)
                    else:
                        result["files"]["changed"].append(path)
                        if details:
                            result["details"][path] = {
                                "old_binary_size": len(old_raw), "new_binary_size": len(new_raw),
                            }

            self._compare_entities(old_zf, new_zf, result)

        return result

    def _compare_entities(self, old_zf, new_zf, result):
        old_users = _read_json_from_zip(old_zf, "users.json").get("users", [])
        new_users = _read_json_from_zip(new_zf, "users.json").get("users", [])
        old_sources = _read_json_from_zip(old_zf, "sources/index.json").get("sources", [])
        new_sources = _read_json_from_zip(new_zf, "sources/index.json").get("sources", [])
        old_chats = _read_json_from_zip(old_zf, "chats/index.json").get("chats", [])
        new_chats = _read_json_from_zip(new_zf, "chats/index.json").get("chats", [])

        old_uid = {u.get("user_id") for u in old_users}
        new_uid = {u.get("user_id") for u in new_users}
        old_sid = {s.get("source_id") for s in old_sources}
        new_sid = {s.get("source_id") for s in new_sources}
        old_cid = {c.get("chat_id") for c in old_chats}
        new_cid = {c.get("chat_id") for c in new_chats}

        s = result["summary"]
        s["users_added"], s["users_removed"] = len(new_uid - old_uid), len(old_uid - new_uid)
        s["sources_added"], s["sources_removed"] = len(new_sid - old_sid), len(old_sid - new_sid)
        s["chats_added"], s["chats_removed"] = len(new_cid - old_cid), len(old_cid - new_cid)

        old_msg = self._collect_message_ids(old_zf, old_chats)
        new_msg = self._collect_message_ids(new_zf, new_chats)
        s["messages_added"], s["messages_removed"] = len(new_msg - old_msg), len(old_msg - new_msg)

    def _collect_message_ids(self, zf, chats):
        ids = set()
        for chat in chats:
            path = chat.get("path")
            if not path:
                continue
            try:
                data = _read_json_from_zip(zf, path)
                for m in data.get("messages", []):
                    ids.add(m.get("message_id"))
            except Exception:
                pass
        return ids
