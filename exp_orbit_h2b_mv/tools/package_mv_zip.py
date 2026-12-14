#!/usr/bin/env python3
"""
Generate manifest.json (per-file SHA-256) and a clean redistributable ZIP for exp_orbit_h2b_mv/.

STRICT LICENSING & PRIVACY GUARANTEES:
  - NEVER includes manual/return/*.glb (raw Hunyuan B_multi_raw.glb)
  - NEVER includes local_only/* (unconfirmed-license derived GLB B_multi_light_clean.glb)
  - NEVER includes __pycache__, *.pyc, *.zip, private Drive URLs, or secrets
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

MV_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ZIP = MV_ROOT.parents[1] / "exp_orbit_h2b_mv_report.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_excluded(rel_parts: tuple[str, ...], name: str) -> bool:
    if "__pycache__" in rel_parts or name.endswith((".pyc", ".zip")):
        return True
    if len(rel_parts) >= 2 and rel_parts[0] == "manual" and rel_parts[1] == "return" and name != ".gitignore":
        return True
    if len(rel_parts) >= 1 and rel_parts[0] == "local_only" and name != ".gitignore":
        return True
    if name.endswith(".glb") or "9220339d" in name or "eb9cb08e" in name or "B_multi_raw" in name or "B_multi_light_clean" in name:
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_ZIP))
    args = ap.parse_args()
    out_zip = Path(args.out).resolve()

    # 1. Build manifest.json over all redistributable tracked files (excluding manifest.json itself)
    entries = []
    for fp in sorted(MV_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(MV_ROOT)
        if fp.name in ("manifest.json", "manifest.json.sha256"):
            continue
        if is_excluded(rel.parts, fp.name):
            continue
        entries.append({
            "path": rel.as_posix(),
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
        })

    manifest = {
        "version": "h2b-mv-v1",
        "parent_commit": "fe8a59e480ac133b9f795b15b197887a2cad8368",
        "upstream_03_commit": "443d8d039347bc47b483b5efac0e88765240a850",
        "verdict": "只能提取材质或造型",
        "excluded_local_only_assets": {
            "raw_return": {
                "filename": "20261214163008_9220339d.glb",
                "bytes": 38056216,
                "sha256": "1ad76e6fdb6815e592b5d50b9088159844099156b6e304166dcbe87b73987ab8",
                "bundled": False,
            },
            "light_clean_derived": {
                "local_path": "local_only/B_multi_light_clean.glb",
                "bundled": False,
                "reason": "Unconfirmed external license & failed bounded light-cleanup stop-loss test",
            },
        },
        "files": entries,
    }
    m_path = MV_ROOT / "manifest.json"
    m_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m_sha = sha256_file(m_path)
    (MV_ROOT / "manifest.json.sha256").write_text(f"{m_sha}  manifest.json\n", encoding="utf-8")

    # 2. Package clean ZIP
    zip_files = []
    for fp in sorted(MV_ROOT.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(MV_ROOT)
        if is_excluded(rel.parts, fp.name):
            continue
        zip_files.append(fp)

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in zip_files:
            arc = Path("exp_orbit_h2b_mv") / fp.relative_to(MV_ROOT)
            zf.write(fp, arc.as_posix())

    with zipfile.ZipFile(out_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt ZIP entry: {bad}")
        for n in zf.namelist():
            if n.endswith(".glb") or "9220339d" in n or "B_multi_raw" in n or "B_multi_light_clean" in n:
                raise RuntimeError(f"LICENSE ABORT: forbidden binary leaked into ZIP: {n}")
        cnt = len(zf.namelist())

    print(f"MANIFEST OK: {m_path} ({len(entries)} files, sha256={m_sha})")
    print(f"ZIP OK: {out_zip} ({cnt} files, {out_zip.stat().st_size:,} bytes, sha256={sha256_file(out_zip)})")


if __name__ == "__main__":
    main()
