"""Shared helpers for tools that load a .sfpkg into memory, edit it, and
write it back out (mutator, repair). Not part of the public API.
"""

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from .checksum import checksum_entry
from .schemas import now_iso


def json_bytes(data) -> bytes:
    return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")


def load_package_files(package_path: Path) -> dict:
    files = {}
    with zipfile.ZipFile(package_path, "r") as zf:
        for name in zf.namelist():
            files[name] = zf.read(name)
    return files


def get_json(files: dict, path: str):
    return json.loads(files[path].decode("utf-8"))


def set_json(files: dict, path: str, data):
    files[path] = json_bytes(data)


def touch_manifest(files: dict):
    if "manifest.json" in files:
        manifest = get_json(files, "manifest.json")
        manifest["updated_at"] = now_iso()
        set_json(files, "manifest.json", manifest)


def rebuild_checksums(files: dict):
    entries = [checksum_entry(p, c) for p, c in sorted(files.items()) if p != "integrity/checksums.json"]
    files["integrity/checksums.json"] = json_bytes({
        "algorithm": "sha256", "files": entries, "generated_at": now_iso(),
    })


def write_package_files(files: dict, output_path: Path) -> Path:
    output_path = Path(output_path)
    if output_path.suffix != ".sfpkg":
        output_path = output_path.with_suffix(".sfpkg")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    temp_dir = Path(tempfile.mkdtemp())
    temp_package = temp_dir / output_path.name
    try:
        with zipfile.ZipFile(temp_package, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path, content in sorted(files.items()):
                if path.startswith("/") or ".." in Path(path).parts:
                    raise RuntimeError(f"Unsafe package path detected: {path}")
                zf.writestr(path, content)
        shutil.move(str(temp_package), str(output_path))
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return output_path


def save_in_place(files: dict, package_path: Path):
    """Overwrite the package at package_path with the current in-memory files."""
    package_path = Path(package_path)
    temp_dir = Path(tempfile.mkdtemp())
    try:
        tmp = temp_dir / package_path.name
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path, content in sorted(files.items()):
                if path.startswith("/") or ".." in Path(path).parts:
                    raise RuntimeError(f"Unsafe package path detected: {path}")
                zf.writestr(path, content)
        shutil.move(str(tmp), str(package_path))
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
