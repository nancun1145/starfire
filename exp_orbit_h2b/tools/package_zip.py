#!/usr/bin/env python3
"""
Package exp_orbit_h2b/ into a clean, self-contained downloadable ZIP archive
(excluding __pycache__ and raw non-redistributable external assets in manual/return/
unless explicitly authorized).
"""

import hashlib
import zipfile
from pathlib import Path

H2B_ROOT = Path(__file__).resolve().parents[1]
OUT_ZIP = H2B_ROOT.parents[1] / "exp_orbit_h2b_phase1_preflight.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    files = []
    for fp in sorted(H2B_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_parts = fp.relative_to(H2B_ROOT).parts
        if "__pycache__" in rel_parts or fp.name.endswith(".pyc"):
            continue
        # Never accidentally bundle non-redistributable manual/return binaries (.glb/.zip)
        if len(rel_parts) >= 2 and rel_parts[0] == "manual" and rel_parts[1] == "return" and fp.name != "README.txt":
            continue
        files.append(fp)

    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in files:
            arcname = Path("exp_orbit_h2b") / fp.relative_to(H2B_ROOT)
            zf.write(fp, arcname.as_posix())

    with zipfile.ZipFile(OUT_ZIP, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt ZIP entry: {bad}")
        count = len(zf.namelist())

    size = OUT_ZIP.stat().st_size
    digest = sha256_file(OUT_ZIP)
    print(f"ZIP OK: {OUT_ZIP} ({count} files, {size:,} bytes, sha256={digest})")


if __name__ == "__main__":
    main()
