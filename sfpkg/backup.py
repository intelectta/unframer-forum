"""
BackupManager - autobackup engine driven by a package's backup_policy.json.

Local filesystem backup is fully functional. Cloud destinations (S3,
Google Drive, Backblaze, private Git) are exposed as a pluggable
`destination_handlers` map so real credentials/SDKs can be wired in
without changing the scheduling/retention logic.
"""

import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .reader import SFPkgReader


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + f"{uuid.uuid4().hex[:6]}Z"


class BackupManager:
    def __init__(self, package_path, backup_root="backups", destination_handlers=None):
        self.package_path = Path(package_path)
        self.backup_root = Path(backup_root)
        self.backup_root.mkdir(parents=True, exist_ok=True)
        # {destination_name: callable(local_backup_path) -> None}
        self.destination_handlers = destination_handlers or {}

    def _policy(self):
        return SFPkgReader(self.package_path).read_json("backup/backup_policy.json")

    def create_backup(self, *, manual=False) -> Path:
        policy = self._policy()
        if not policy.get("backup_enabled", True) and not manual:
            raise RuntimeError("Automatic backups are disabled in backup_policy.json")

        forum_id = SFPkgReader(self.package_path).forum().get("forum_id", "forum")
        backup_name = f"{forum_id}_{_timestamp()}.sfpkg"
        dest = self.backup_root / backup_name
        shutil.copy2(self.package_path, dest)

        for dest_name in policy.get("destinations", ["local"]):
            if dest_name == "local":
                continue
            handler = self.destination_handlers.get(dest_name)
            if handler:
                handler(dest)
            else:
                # No credentials/SDK wired up: record intent, don't fail the backup.
                (self.backup_root / f"{backup_name}.{dest_name}.pending").write_text(
                    f"Destination '{dest_name}' configured but no handler registered.\n"
                )

        self._apply_retention(policy.get("retain_last", 14))
        return dest

    def _apply_retention(self, retain_last: int):
        backups = sorted(self.backup_root.glob("*.sfpkg"), key=lambda p: p.stat().st_mtime)
        excess = len(backups) - retain_last
        for old in backups[:max(0, excess)]:
            old.unlink()

    def list_backups(self):
        return sorted(self.backup_root.glob("*.sfpkg"), key=lambda p: p.stat().st_mtime, reverse=True)

    def latest_backup(self):
        backups = self.list_backups()
        return backups[0] if backups else None

    def run_scheduler_once(self):
        """Convenience for cron/systemd-timer style invocation:
        call this on a schedule matching backup_frequency."""
        return self.create_backup(manual=False)

    def run_blocking_loop(self, interval_seconds=None, iterations=None):
        """Simple blocking loop for demos/tests. In production, prefer an
        OS-level scheduler (cron, systemd timer, k8s CronJob) calling
        run_scheduler_once()."""
        policy = self._policy()
        freq_seconds = interval_seconds or self._frequency_to_seconds(policy.get("backup_frequency", "daily"))
        count = 0
        while iterations is None or count < iterations:
            self.run_scheduler_once()
            count += 1
            if iterations is not None and count >= iterations:
                break
            time.sleep(freq_seconds)

    @staticmethod
    def _frequency_to_seconds(frequency: str) -> int:
        return {"hourly": 3600, "daily": 86400, "weekly": 604800, "monthly": 2592000}.get(frequency, 86400)
