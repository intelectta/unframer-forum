"""
ReseedManager - detects the failure triggers configured in reseed/reseed.json
(e.g. "forum unreachable") and reseeds a new working package from the most
recent valid backup, per SD principle: "the package is the forum; the
server is only a temporary execution environment."
"""

import shutil
import socket
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .backup import BackupManager
from .reader import SFPkgReader
from .repair import SFPkgRepair
from .validator import SFPkgValidator


@dataclass
class ReachabilityResult:
    url: str
    reachable: bool
    detail: str


class ReseedManager:
    def __init__(self, package_path, backup_root="backups", instances_root="instances"):
        self.package_path = Path(package_path)
        self.backup_manager = BackupManager(package_path, backup_root=backup_root)
        self.instances_root = Path(instances_root)
        self.instances_root.mkdir(parents=True, exist_ok=True)
        self._consecutive_failures = 0

    # ---- reachability -------------------------------------------------
    def check_reachable(self, timeout=5) -> ReachabilityResult:
        deploy = SFPkgReader(self.package_path).read_json("deploy.json")
        url = deploy.get("target_url")
        if not url:
            return ReachabilityResult(url="", reachable=False, detail="No target_url configured")

        parsed = urlparse(url)
        try:
            if parsed.scheme in ("http", "https"):
                req = urllib.request.Request(url, method="HEAD")
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    ok = 200 <= resp.status < 500
                    return ReachabilityResult(url=url, reachable=ok, detail=f"HTTP {resp.status}")
            else:
                host = parsed.hostname or url
                port = parsed.port or 80
                with socket.create_connection((host, port), timeout=timeout):
                    return ReachabilityResult(url=url, reachable=True, detail="TCP connect ok")
        except Exception as e:
            return ReachabilityResult(url=url, reachable=False, detail=str(e))

    def poll_and_maybe_reseed(self, timeout=5):
        """Call this on the interval configured in reseed.json
        (check_interval_seconds). Returns (result, reseed_triggered)."""
        reseed_cfg = SFPkgReader(self.package_path).read_json("reseed/reseed.json")
        threshold = reseed_cfg.get("unreachable_after_failed_checks", 3)
        triggers = reseed_cfg.get("failure_triggers", {})

        result = self.check_reachable(timeout=timeout)
        if result.reachable:
            self._consecutive_failures = 0
            return result, False

        self._consecutive_failures += 1
        if triggers.get("forum_unreachable") and self._consecutive_failures >= threshold:
            self.trigger_reseed(reason=f"forum_unreachable after {self._consecutive_failures} checks: {result.detail}")
            self._consecutive_failures = 0
            return result, True

        return result, False

    # ---- reseed execution -----------------------------------------------
    def trigger_reseed(self, reason="manual_reseed"):
        """
        1. Find the newest valid backup (or the live package itself if it's
           still readable and valid).
        2. Repair it defensively.
        3. Materialize a fresh instance directory (simulated deployment).
        4. Return a report; caller is responsible for pointing the real
           host/DNS at the new instance and notifying members.
        """
        source_candidate = self._pick_source_package()
        if source_candidate is None:
            raise RuntimeError("No valid package or backup available to reseed from")

        forum_id = SFPkgReader(source_candidate).forum().get("forum_id", "forum")
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        instance_dir = self.instances_root / f"{forum_id}_{ts}"
        instance_dir.mkdir(parents=True)

        repaired_path = instance_dir / "restored.sfpkg"
        repair_result = SFPkgRepair(source_candidate).repair(repaired_path, force=True)

        if not repair_result["valid"]:
            raise RuntimeError(
                "Reseed failed: restored package is still invalid: " + "; ".join(repair_result["unrepairable"])
            )

        # "Deploy" = make this the new live package.
        shutil.copy2(repaired_path, self.package_path)

        report = {
            "reason": reason,
            "source_package": str(source_candidate),
            "restored_instance": str(instance_dir),
            "repairs_applied": repair_result["repairs"],
            "warnings": repair_result["warnings"],
            "members_to_notify": [u.get("email") or u.get("whatsapp")
                                   for u in SFPkgReader(self.package_path).users()],
        }
        (instance_dir / "reseed_report.json").write_text(
            __import__("json").dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return report

    def _pick_source_package(self):
        is_valid, _errors, _warnings = SFPkgValidator(self.package_path).validate()
        if is_valid:
            return self.package_path

        for backup in self.backup_manager.list_backups():
            is_valid, _errors, _warnings = SFPkgValidator(backup).validate()
            if is_valid:
                return backup
        # last resort: newest backup even if invalid, repair may fix it
        return self.backup_manager.latest_backup()
