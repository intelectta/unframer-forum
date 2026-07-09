"""SFPkgImporter - rebuild a .sfpkg archive from an exported folder tree."""

import json
from pathlib import Path

from ._editing import rebuild_checksums, touch_manifest, write_package_files
from .constants import REQUIRED_FILES
from .validator import SFPkgValidator


class SFPkgImporter:
    def __init__(self, source_dir):
        self.source_dir = Path(source_dir)
        if not self.source_dir.exists():
            raise FileNotFoundError(f"Source directory not found: {self.source_dir}")

    def import_folder(self, output_path):
        for required in REQUIRED_FILES:
            if not (self.source_dir / required).exists() and required != "integrity/checksums.json":
                raise FileNotFoundError(f"Required file missing from folder: {required}")

        files = {}
        for path in self.source_dir.rglob("*"):
            if path.is_file():
                rel = str(path.relative_to(self.source_dir)).replace("\\", "/")
                files[rel] = path.read_bytes()

        # Validate JSON files parse cleanly before packaging.
        for path, content in files.items():
            if path.endswith(".json"):
                try:
                    json.loads(content.decode("utf-8"))
                except Exception as e:
                    raise ValueError(f"Invalid JSON in {path}: {e}")

        touch_manifest(files)
        rebuild_checksums(files)

        output_path = Path(output_path)
        if output_path.exists():
            output_path.unlink()

        written = write_package_files(files, output_path)

        is_valid, errors, warnings = SFPkgValidator(written).validate()
        if not is_valid:
            raise RuntimeError("Imported package failed validation:\n" + "\n".join(errors))

        return written, warnings
