#!/usr/bin/env python3
"""
Package exp_orbit_h2b/ into a clean, self-contained downloadable ZIP archive
(excluding __pycache__ and raw non-redistributable external assets in manual/return/
unless explicitly authorized).
"""

import argparse
import hashlib
import zipfile
from pathlib import Path

H2B_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_ZIP = H2B_ROOT.parents[1] / "exp_orbit_h2b_phase2_formal.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT_ZIP))
    args = ap.parse_args()
    out_zip = Path(args.out).resolve()

    files = []
    for fp in sorted(H2B_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel_parts = fp.relative_to(H2B_ROOT).parts
        if "__pycache__" in rel_parts or fp.name.endswith(".pyc") or fp.name.endswith(".zip"):
            continue
        # Exclude compiled Linux ELF helper binary (rebuilt deterministically from tools/qem_and_bake.cpp)
        if len(rel_parts) == 2 and rel_parts[0] == "tools" and rel_parts[1] == "qem_and_bake":
            continue
        # NEVER bundle non-redistributable manual/return binaries (.glb/.zip)
        if len(rel_parts) >= 2 and rel_parts[0] == "manual" and rel_parts[1] == "return" and fp.name not in ("README.txt", ".gitignore"):
            continue
        if "cowl_hunyuan" in fp.name or "20261214114255_eb9cb08e" in fp.name:
            continue
        files.append(fp)

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in files:
            arcname = Path("exp_orbit_h2b") / fp.relative_to(H2B_ROOT)
            zf.write(fp, arcname.as_posix())

    with zipfile.ZipFile(out_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt ZIP entry: {bad}")
        names = zf.namelist()
        for n in names:
            if "cowl_hunyuan" in n or "20261214114255_eb9cb08e" in n:
                raise RuntimeError(f"SECURITY/LICENSE ABORT: raw asset leaked into ZIP: {n}")
        count = len(names)

    size = out_zip.stat().st_size
    digest = sha256_file(out_zip)
    print(f"ZIP OK: {out_zip} ({count} files, {size:,} bytes, sha256={digest})")


if __name__ == "__main__":
    main()
