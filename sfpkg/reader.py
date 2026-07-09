"""SFPkgReader - open a .sfpkg and read forum metadata without extracting it."""

import json
import zipfile
from pathlib import Path


class SFPkgReader:
    def __init__(self, package_path):
        self.package_path = Path(package_path)
        if not self.package_path.exists():
            raise FileNotFoundError(f"Package not found: {self.package_path}")

    def _open(self):
        return zipfile.ZipFile(self.package_path, "r")

    def namelist(self):
        with self._open() as zf:
            return zf.namelist()

    def read_json(self, path):
        with self._open() as zf:
            with zf.open(path) as fh:
                return json.loads(fh.read().decode("utf-8"))

    def read_bytes(self, path):
        with self._open() as zf:
            return zf.read(path)

    def exists(self, path) -> bool:
        return path in self.namelist()

    def manifest(self):
        return self.read_json("manifest.json")

    def forum(self):
        return self.read_json("forum.json")

    def users(self):
        return self.read_json("users.json").get("users", [])

    def invitations(self):
        return self.read_json("invitations.json").get("invitations", [])

    def sources(self):
        return self.read_json("sources/index.json").get("sources", [])

    def chats(self):
        return self.read_json("chats/index.json").get("chats", [])

    def chat(self, path):
        return self.read_json(path)

    def comments(self):
        if self.exists("comments/index.json"):
            return self.read_json("comments/index.json").get("comments", [])
        return []

    def features(self):
        return self.forum().get("features", {})

    def summary(self) -> dict:
        manifest = self.manifest()
        forum = self.forum()
        return {
            "title": forum.get("title"),
            "forum_id": forum.get("forum_id"),
            "sfpkg_version": manifest.get("sfpkg_version"),
            "status": forum.get("status"),
            "membership_mode": forum.get("membership", {}).get("mode"),
            "public_view": forum.get("visibility", {}).get("public_view"),
            "users": len(self.users()),
            "invitations": len(self.invitations()),
            "sources": len(self.sources()),
            "chats": len(self.chats()),
            "comments": len(self.comments()),
            "reseed_available": self.exists("reseed/reseed.json"),
        }
