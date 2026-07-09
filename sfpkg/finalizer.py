"""SFPkgFinalizer - Step 1K: turn a draft .sfpkg into a stable release package.

Finalization:
  1. Validates the source (draft) package.
  2. Copies all its files into a new package (the draft is never modified).
  3. Stamps manifest.json with package_state / finalized_at / finalization metadata.
  4. Ensures integrity/signature.json exists (unsigned placeholder).
  5. Rebuilds checksums.
  6. Optionally marks the package as "locked" (immutable release).
  7. Validates the finalized output before returning.

Locked packages are enforced read-only by SFPkgMutator (see mutator.py's
_ensure_not_locked) - any further work must fork a new draft.
"""

from pathlib import Path

from ._editing import get_json, json_bytes, load_package_files, rebuild_checksums, set_json, write_package_files
from .schemas import now_iso
from .validator import SFPkgValidator


class SFPkgFinalizer:
    def __init__(self, package_path):
        self.package_path = Path(package_path)

    def finalize(self, output_path, lock=False, release_label=None):
        is_valid, errors, warnings = SFPkgValidator(self.package_path).validate()
        if not is_valid:
            raise RuntimeError("Cannot finalize invalid package:\n" + "\n".join(errors))

        files = load_package_files(self.package_path)
        finalized_at = now_iso()

        manifest = get_json(files, "manifest.json")
        manifest["updated_at"] = finalized_at
        manifest["package_state"] = "locked" if lock else "finalized"
        manifest["finalized_at"] = finalized_at
        if release_label:
            manifest["release_label"] = release_label
        manifest["finalization"] = {
            "finalized": True,
            "locked": bool(lock),
            "finalized_at": finalized_at,
            "release_label": release_label,
            "source_package": str(self.package_path),
            "signature_required": False,
            "signed": False,
        }
        set_json(files, "manifest.json", manifest)

        if "integrity/signature.json" not in files:
            files["integrity/signature.json"] = json_bytes({
                "signed": False, "signature_type": None,
                "public_key_id": None, "signature": None, "signed_at": None,
            })

        rebuild_checksums(files)

        output_path = write_package_files(files, output_path)

        final_valid, final_errors, final_warnings = SFPkgValidator(output_path).validate()
        if not final_valid:
            output_path.unlink()
            raise RuntimeError("Finalized package is invalid:\n" + "\n".join(final_errors))

        return {
            "output": output_path,
            "locked": bool(lock),
            "release_label": release_label,
            "warnings": warnings + final_warnings,
        }
