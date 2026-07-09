"""SFPkgExporter - export a .sfpkg archive into a plain folder tree."""

import shutil
import zipfile
from pathlib import Path

from .validator import SFPkgValidator


class SFPkgExporter:
    def __init__(self, package_path):
        self.package_path = Path(package_path)

    def export(self, output_dir, overwrite=False):
        is_valid, errors, _warnings = SFPkgValidator(self.package_path).validate()
        if not is_valid:
            raise RuntimeError("Package is invalid, refusing to export:\n" + "\n".join(errors))

        output_dir = Path(output_dir)
        if output_dir.exists():
            if not overwrite:
                raise FileExistsError(f"Output directory exists: {output_dir} (use overwrite=True)")
            shutil.rmtree(output_dir)
        output_dir.mkdir(parents=True)

        with zipfile.ZipFile(self.package_path, "r") as zf:
            for name in zf.namelist():
                if name.startswith("/") or ".." in Path(name).parts:
                    raise RuntimeError(f"Unsafe path in package: {name}")
                target = output_dir / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(name) as src, open(target, "wb") as dst:
                    dst.write(src.read())

        return output_dir
