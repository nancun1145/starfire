#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 06 / H2 Compare)
Reproducible Pinned Upstream Input Fetcher & SHA-256 Verifier (Pure Python 3.12 Stdlib).

When run from a clean checkout of `nancun1145/starfire` (or given existing read-only
reference directories via CLI flags / environment variables), this helper extracts
the exact pinned upstream read-only inputs into a local `.pinned_inputs/` cache and
verifies ALL pinned SHA-256 digests:

  Pinned commits & subtrees:
    - H1  (ffa143041e01e9a947411b73df37603da393df59): exp_orbit_station_h1/
    - H2A (443d8d039347bc47b483b5efac0e88765240a850): exp_orbit_h2a/exchange/
    - H2B (fe8a59e480ac133b9f795b15b197887a2cad8368): exp_orbit_h2b/exchange/candidates_v1/
    - F   (feb35f8dfa5db649a8402b25a6bc08c353e6e18b): exp_f_ship_npr/shaders/

  Authoritative pinned SHA-256 digests:
    - station_spec.json        : 6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b
    - cowl_v1/cowl.glb         : af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3
    - station_v1/freeze.json   : c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382
    - cowl_v1/freeze.json      : 6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397
    - candidates_v1/freeze.json: 71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e
    - PLUS every file listed inside all three freeze.json manifests and all 9 F shaders.

Usage examples:
  # Clean checkout using git archive (extracts into exp_orbit_h2_compare/.pinned_inputs/):
  python3 exp_orbit_h2_compare/tools/fetch_pinned_inputs.py

  # Clean checkout where remote experiment branches haven't been fetched yet:
  python3 exp_orbit_h2_compare/tools/fetch_pinned_inputs.py --fetch-missing

  # Using existing read-only reference directories (symlink or copy into cache):
  python3 exp_orbit_h2_compare/tools/fetch_pinned_inputs.py \\
      --h1-dir /path/to/exp_orbit_station_h1 \\
      --h2a-dir /path/to/exp_orbit_h2a \\
      --h2b-dir /path/to/exp_orbit_h2b \\
      --f-dir /path/to/exp_f_ship_npr
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Pinned Upstream Contracts
# ---------------------------------------------------------------------------
PINNED_COMMITS: Dict[str, Dict[str, str]] = {
    "h1": {
        "branch": "exp/orbit-station-h1",
        "commit": "ffa143041e01e9a947411b73df37603da393df59",
        "subpath": "exp_orbit_station_h1",
    },
    "h2a": {
        "branch": "exp/orbit-h2a",
        "commit": "443d8d039347bc47b483b5efac0e88765240a850",
        "subpath": "exp_orbit_h2a/exchange",
    },
    "h2b": {
        "branch": "exp/orbit-h2b",
        "commit": "fe8a59e480ac133b9f795b15b197887a2cad8368",
        "subpath": "exp_orbit_h2b/exchange/candidates_v1",
    },
    "f_ship_npr": {
        "branch": "exp/f-ship-npr",
        "commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
        "subpath": "exp_f_ship_npr/shaders",
    },
}

PINNED_TOP_LEVEL_SHA256: Dict[str, str] = {
    "station_spec.json": "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
    "cowl_v1/cowl.glb": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
    "station_v1/freeze.json": "c1dc5880db964c17e4d398329b90a51412e6893952f9fbfd0e3c9034f780d382",
    "cowl_v1/freeze.json": "6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397",
    "candidates_v1/freeze.json": "71a710c3ff7a3852ba3b49d9cac7ef49fca1a15294a03a419525415b1046f64e",
}

PINNED_F_SHADERS_SHA256: Dict[str, str] = {
    "composite.frag.glsl": "d3925ba976acd6a8da0d1d26b2442828d4856901399a494042a9f7eeb26b0a64",
    "f0_kuwahara.frag.glsl": "36b5f5a94aa132ac50de94faf3ad5a697e365ce0eb3dc88dba74419cd2a3a1c2",
    "f0_t7.frag.glsl": "3a9a89950245050e573b2619a380a0173912c9c616e87c28f28780a19d3ffb7a",
    "f0_tensor.frag.glsl": "e43c3efb894b9b0971f38de33abdd7880245874988398b291872a169fc22e65a",
    "f1_painterly.frag.glsl": "594ce87ce430dc8b97a4c21f332f5540215a5234de0bd4e8cbb6330e3346f843",
    "f3_brushstroke.frag.glsl": "63aa7a8c5be37994f09a4235bfb6d0bf1c8e98b91734893d0919901af16062fa",
    "fullscreen.vert.glsl": "883bf0d42d0aeea7dcf20c1cdb818b53276bce0b9334182c15eec53bc432e377",
    "mask_depth.frag.glsl": "34e9d17f787061a4cb528948d3ec22d60f36946e0e77788df56c52b6b915257c",
    "ship_common.vert.glsl": "49042873b5d3535da3aa0cfc6d585312f4f18c65c488f41230983b913797d144",
}


# ---------------------------------------------------------------------------
# Path & Filesystem Utilities
# ---------------------------------------------------------------------------
def discover_compare_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if p.name == "exp_orbit_h2_compare" or (p / "tools").is_dir() and (p / "deliverables").is_dir():
            return p
    return here.parents[1]


def discover_repo_root(compare_root: Path) -> Path:
    env_repo = os.environ.get("STARFIRE_REPO_ROOT")
    if env_repo:
        return Path(env_repo).expanduser().resolve()
    for candidate in (compare_root.parent, *compare_root.parents):
        if (candidate / ".git").exists() or (candidate / "exp_orbit_station_h1").is_dir():
            return candidate
    return compare_root.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _chmod_writable_tree(path: Path) -> None:
    if path.is_symlink():
        return
    if path.is_dir():
        try:
            os.chmod(path, stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
        except OSError:
            pass
        for root, dirs, files in os.walk(path):
            rp = Path(root)
            for d in dirs:
                dp = rp / d
                if not dp.is_symlink():
                    try:
                        os.chmod(dp, 0o755)
                    except OSError:
                        pass
            for fn in files:
                fp = rp / fn
                if not fp.is_symlink():
                    try:
                        os.chmod(fp, 0o644)
                    except OSError:
                        pass
    elif path.exists():
        try:
            os.chmod(path, 0o644)
        except OSError:
            pass


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        if not path.is_symlink():
            _chmod_writable_tree(path)
        path.unlink()
    elif path.is_dir():
        _chmod_writable_tree(path)
        shutil.rmtree(path)


def _set_files_readonly(path: Path) -> None:
    """Mark extracted regular files read-only (0o444) while keeping directories traversable."""
    if path.is_symlink():
        return
    if path.is_file():
        try:
            os.chmod(path, 0o444)
        except OSError:
            pass
        return
    if path.is_dir():
        for root, _, files in os.walk(path):
            rp = Path(root)
            for fn in files:
                fp = rp / fn
                if not fp.is_symlink():
                    try:
                        os.chmod(fp, 0o444)
                    except OSError:
                        pass


# ---------------------------------------------------------------------------
# Git Archive & Read-Only Directory Staging
# ---------------------------------------------------------------------------
def git_commit_exists(repo_root: Path, commit: str) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "cat-file", "-t", commit],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and proc.stdout.strip() == "commit"


def ensure_git_commit(repo_root: Path, key: str, fetch_missing: bool) -> Tuple[bool, str]:
    meta = PINNED_COMMITS[key]
    commit = meta["commit"]
    if git_commit_exists(repo_root, commit):
        return True, f"commit {commit[:10]} present in local git object store"
    if not fetch_missing:
        return (
            False,
            f"commit {commit} ({meta['branch']}) not found in {repo_root}; "
            f"re-run with --fetch-missing or pass explicit --{key.split('_')[0]}-dir",
        )
    branch = meta["branch"]
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "fetch", "origin", branch],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return False, f"git fetch origin {branch} failed: {proc.stderr.strip()}"
    if git_commit_exists(repo_root, commit):
        return True, f"fetched {branch} -> commit {commit[:10]} available"
    return False, f"fetched {branch} but pinned commit {commit} still missing"


def extract_via_git_archive(
    repo_root: Path,
    commit: str,
    subpath: str,
    cache_dir: Path,
    force: bool = False,
) -> Path:
    dest = cache_dir / subpath
    if dest.exists() or dest.is_symlink():
        if not force:
            return dest
        _remove_path(dest)

    proc = subprocess.run(
        ["git", "-C", str(repo_root), "archive", "--format=tar", commit, "--", subpath],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git archive {commit} -- {subpath} failed: {err}")

    cache_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as tf:
        tf.extractall(path=cache_dir, filter="data")

    if not dest.exists():
        raise RuntimeError(f"Expected extracted path missing after git archive: {dest}")
    _set_files_readonly(dest)
    return dest


def stage_from_existing_dir(
    src_subpath: Path,
    dest_subpath: Path,
    copy_mode: bool,
    force: bool = False,
) -> Path:
    src_resolved = src_subpath.resolve()
    if not src_resolved.exists():
        raise FileNotFoundError(f"Read-only source path does not exist: {src_subpath}")

    if dest_subpath.exists() or dest_subpath.is_symlink():
        if dest_subpath.is_symlink() and not copy_mode and dest_subpath.resolve() == src_resolved and not force:
            return dest_subpath
        if not force and not dest_subpath.is_symlink() and copy_mode:
            return dest_subpath
        _remove_path(dest_subpath)

    dest_subpath.parent.mkdir(parents=True, exist_ok=True)
    if copy_mode:
        if src_resolved.is_dir():
            shutil.copytree(src_resolved, dest_subpath)
        else:
            shutil.copy2(src_resolved, dest_subpath)
        _set_files_readonly(dest_subpath)
    else:
        os.symlink(src_resolved, dest_subpath)
    return dest_subpath


# ---------------------------------------------------------------------------
# Verification Engine
# ---------------------------------------------------------------------------
def verify_single_file(path: Path, expected_sha256: str, expected_bytes: Optional[int] = None) -> Dict[str, Any]:
    if not path.is_file():
        return {
            "path": str(path),
            "exists": False,
            "expected_sha256": expected_sha256,
            "actual_sha256": None,
            "expected_bytes": expected_bytes,
            "actual_bytes": None,
            "passed": False,
            "error": "MISSING_FILE",
        }
    actual_bytes = path.stat().st_size
    actual_sha256 = sha256_file(path)
    sha_ok = actual_sha256 == expected_sha256
    size_ok = (expected_bytes is None) or (actual_bytes == expected_bytes)
    err = None
    if not sha_ok:
        err = f"SHA256_MISMATCH (got {actual_sha256}, expected {expected_sha256})"
    elif not size_ok:
        err = f"SIZE_MISMATCH (got {actual_bytes}, expected {expected_bytes})"
    return {
        "path": str(path),
        "exists": True,
        "expected_sha256": expected_sha256,
        "actual_sha256": actual_sha256,
        "expected_bytes": expected_bytes,
        "actual_bytes": actual_bytes,
        "passed": sha_ok and size_ok,
        "error": err,
    }


def verify_freeze_manifest(freeze_path: Path, expected_freeze_sha256: str) -> Dict[str, Any]:
    top = verify_single_file(freeze_path, expected_freeze_sha256)
    result: Dict[str, Any] = {
        "freeze_json": top,
        "manifest_files_checked": 0,
        "manifest_files_passed": 0,
        "manifest_failures": [],
        "passed": False,
    }
    if not top["passed"]:
        result["manifest_failures"].append({"entry": "freeze.json", "error": top["error"]})
        return result

    data = json.loads(freeze_path.read_text(encoding="utf-8"))
    base_dir = freeze_path.parent
    files_list = data.get("files", [])
    result["manifest_files_checked"] = len(files_list)
    passed_count = 0
    for item in files_list:
        rel = item["path"]
        chk = verify_single_file(base_dir / rel, item["sha256"], item.get("bytes"))
        if chk["passed"]:
            passed_count += 1
        else:
            result["manifest_failures"].append({"entry": rel, "error": chk["error"]})
    result["manifest_files_passed"] = passed_count
    result["passed"] = top["passed"] and (passed_count == len(files_list))
    return result


def resolve_optional_dir(cli_val: Optional[Path], env_name: str) -> Optional[Path]:
    if cli_val is not None:
        return cli_val.expanduser().resolve()
    env_val = os.environ.get(env_name)
    if env_val:
        return Path(env_val).expanduser().resolve()
    return None


def main() -> int:
    compare_root = discover_compare_root()
    repo_root_default = discover_repo_root(compare_root)
    cache_default = Path(
        os.environ.get("STARFIRE_PINNED_INPUTS_DIR", str(compare_root / ".pinned_inputs"))
    ).expanduser()

    parser = argparse.ArgumentParser(
        description=(
            "Extract pinned read-only upstream inputs (H2A exchange, H2B candidates_v1, "
            "F shaders, H1 station_spec) via git archive or existing dirs into .pinned_inputs/ "
            "and verify all pinned SHA-256 digests."
        )
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=repo_root_default,
        help="Path to clean checkout of nancun1145/starfire (env: STARFIRE_REPO_ROOT)",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=cache_default,
        help="Destination cache directory (default: exp_orbit_h2_compare/.pinned_inputs; env: STARFIRE_PINNED_INPUTS_DIR)",
    )
    parser.add_argument(
        "--h1-dir",
        type=Path,
        default=None,
        help="Optional existing read-only exp_orbit_station_h1 dir (env: STARFIRE_H1_DIR)",
    )
    parser.add_argument(
        "--h2a-dir",
        type=Path,
        default=None,
        help="Optional existing read-only exp_orbit_h2a dir containing exchange/ (env: STARFIRE_H2A_DIR)",
    )
    parser.add_argument(
        "--h2b-dir",
        type=Path,
        default=None,
        help="Optional existing read-only exp_orbit_h2b dir containing exchange/candidates_v1/ (env: STARFIRE_H2B_DIR)",
    )
    parser.add_argument(
        "--f-dir",
        type=Path,
        default=None,
        help="Optional existing read-only exp_f_ship_npr dir containing shaders/ (env: STARFIRE_F_DIR)",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "git-archive", "symlink", "copy", "verify-only"),
        default="auto",
        help=(
            "Acquisition mode: 'auto' uses symlink for explicitly supplied --*-dir paths and "
            "git archive otherwise; 'git-archive' always extracts from pinned git commits; "
            "'copy' copies read-only from supplied dirs; 'verify-only' verifies existing paths without staging."
        ),
    )
    parser.add_argument(
        "--fetch-missing",
        action="store_true",
        help="If a pinned git commit is missing locally, run 'git fetch origin <branch>' automatically.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing entries inside --cache-dir.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write full JSON verification report.",
    )
    args = parser.parse_args()

    repo_root = args.repo_root.expanduser().resolve()
    cache_dir = args.cache_dir.expanduser().resolve()

    h1_src = resolve_optional_dir(args.h1_dir, "STARFIRE_H1_DIR")
    h2a_src = resolve_optional_dir(args.h2a_dir, "STARFIRE_H2A_DIR")
    h2b_src = resolve_optional_dir(args.h2b_dir, "STARFIRE_H2B_DIR")
    f_src = resolve_optional_dir(args.f_dir, "STARFIRE_F_DIR")

    # Default H1 fallback to repo checkout's exp_orbit_station_h1 if present
    if h1_src is None and (repo_root / "exp_orbit_station_h1" / "station_spec.json").is_file():
        h1_src = (repo_root / "exp_orbit_station_h1").resolve()

    staging_log: Dict[str, Any] = {}
    errors: List[str] = []

    def acquire_subtree(
        key: str,
        explicit_dir: Optional[Path],
        rel_inside_dir: Optional[str],
        cache_rel: str,
    ) -> Optional[Path]:
        """Acquire or resolve a pinned subtree and return its resolved Path."""
        dest = cache_dir / cache_rel
        if args.mode == "verify-only":
            if explicit_dir is not None:
                p = explicit_dir / rel_inside_dir if rel_inside_dir else explicit_dir
                staging_log[key] = {"mode": "verify-only", "source": str(p)}
                return p
            staging_log[key] = {"mode": "verify-only", "source": str(dest)}
            return dest

        use_dir = (explicit_dir is not None) and (args.mode != "git-archive")
        if use_dir:
            assert explicit_dir is not None
            if rel_inside_dir and (explicit_dir / rel_inside_dir).exists():
                src = explicit_dir / rel_inside_dir
            elif rel_inside_dir and not (explicit_dir / rel_inside_dir).exists() and explicit_dir.exists():
                src = explicit_dir
            else:
                src = explicit_dir / rel_inside_dir if rel_inside_dir else explicit_dir
            copy_mode = args.mode == "copy"
            try:
                staged = stage_from_existing_dir(src, dest, copy_mode=copy_mode, force=args.force)
                staging_log[key] = {
                    "mode": "copy" if copy_mode else "symlink",
                    "source": str(src),
                    "staged_path": str(staged),
                }
                return staged
            except Exception as exc:
                errors.append(f"[{key}] staging from dir failed: {exc}")
                staging_log[key] = {"mode": "error", "error": str(exc)}
                return None

        # git archive path
        ok, msg = ensure_git_commit(repo_root, key, fetch_missing=args.fetch_missing)
        if not ok:
            errors.append(f"[{key}] {msg}")
            staging_log[key] = {"mode": "git-archive", "error": msg}
            return None
        commit = PINNED_COMMITS[key]["commit"]
        subpath = PINNED_COMMITS[key]["subpath"]
        try:
            staged = extract_via_git_archive(repo_root, commit, subpath, cache_dir, force=args.force)
            staging_log[key] = {
                "mode": "git-archive",
                "commit": commit,
                "subpath": subpath,
                "staged_path": str(staged),
                "note": msg,
            }
            return staged
        except Exception as exc:
            errors.append(f"[{key}] git archive failed: {exc}")
            staging_log[key] = {"mode": "git-archive", "error": str(exc)}
            return None

    # 1. Acquire / locate each pinned subtree
    # H1: either use repo_root/exp_orbit_station_h1 or git archive if missing
    if h1_src is not None and args.mode != "git-archive":
        h1_dir_resolved = h1_src
        staging_log["h1"] = {"mode": "existing-readonly-dir", "source": str(h1_dir_resolved)}
    elif args.mode == "verify-only":
        h1_dir_resolved = cache_dir / "exp_orbit_station_h1"
        staging_log["h1"] = {"mode": "verify-only", "source": str(h1_dir_resolved)}
    else:
        h1_dir_resolved = acquire_subtree("h1", None, None, "exp_orbit_station_h1")

    h2a_exchange = acquire_subtree("h2a", h2a_src, "exchange", "exp_orbit_h2a/exchange")
    h2b_cand = acquire_subtree(
        "h2b", h2b_src, "exchange/candidates_v1", "exp_orbit_h2b/exchange/candidates_v1"
    )
    f_shaders = acquire_subtree("f_ship_npr", f_src, "shaders", "exp_f_ship_npr/shaders")

    # 2. Verify all top-level pinned SHA-256 digests
    top_checks: Dict[str, Any] = {}
    if h1_dir_resolved is not None:
        top_checks["h1/station_spec.json"] = verify_single_file(
            h1_dir_resolved / "station_spec.json",
            PINNED_TOP_LEVEL_SHA256["station_spec.json"],
        )
    else:
        top_checks["h1/station_spec.json"] = {"passed": False, "error": "H1_DIR_UNAVAILABLE"}

    if h2a_exchange is not None:
        top_checks["station_v1/station_spec.json"] = verify_single_file(
            h2a_exchange / "station_v1" / "station_spec.json",
            PINNED_TOP_LEVEL_SHA256["station_spec.json"],
        )
        top_checks["cowl_v1/cowl.glb"] = verify_single_file(
            h2a_exchange / "cowl_v1" / "cowl.glb",
            PINNED_TOP_LEVEL_SHA256["cowl_v1/cowl.glb"],
        )
        top_checks["station_v1/assets/meshes/cowl_replaceable_v1.glb"] = verify_single_file(
            h2a_exchange / "station_v1" / "assets" / "meshes" / "cowl_replaceable_v1.glb",
            PINNED_TOP_LEVEL_SHA256["cowl_v1/cowl.glb"],
        )
        top_checks["station_v1/freeze.json"] = verify_single_file(
            h2a_exchange / "station_v1" / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["station_v1/freeze.json"],
        )
        top_checks["cowl_v1/freeze.json"] = verify_single_file(
            h2a_exchange / "cowl_v1" / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["cowl_v1/freeze.json"],
        )
    else:
        for k in (
            "station_v1/station_spec.json",
            "cowl_v1/cowl.glb",
            "station_v1/assets/meshes/cowl_replaceable_v1.glb",
            "station_v1/freeze.json",
            "cowl_v1/freeze.json",
        ):
            top_checks[k] = {"passed": False, "error": "H2A_EXCHANGE_UNAVAILABLE"}

    if h2b_cand is not None:
        top_checks["candidates_v1/P_cowl_v1.glb"] = verify_single_file(
            h2b_cand / "P_cowl_v1.glb",
            PINNED_TOP_LEVEL_SHA256["cowl_v1/cowl.glb"],
        )
        top_checks["candidates_v1/freeze.json"] = verify_single_file(
            h2b_cand / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["candidates_v1/freeze.json"],
        )
    else:
        for k in ("candidates_v1/P_cowl_v1.glb", "candidates_v1/freeze.json"):
            top_checks[k] = {"passed": False, "error": "H2B_CANDIDATES_UNAVAILABLE"}

    # 3. Verify every entry inside all three freeze.json manifests
    freeze_audits: Dict[str, Any] = {}
    if h2a_exchange is not None:
        freeze_audits["cowl_v1"] = verify_freeze_manifest(
            h2a_exchange / "cowl_v1" / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["cowl_v1/freeze.json"],
        )
        freeze_audits["station_v1"] = verify_freeze_manifest(
            h2a_exchange / "station_v1" / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["station_v1/freeze.json"],
        )
    if h2b_cand is not None:
        freeze_audits["candidates_v1"] = verify_freeze_manifest(
            h2b_cand / "freeze.json",
            PINNED_TOP_LEVEL_SHA256["candidates_v1/freeze.json"],
        )

    # 4. Verify all 9 pinned F shader files (feb35f8)
    f_shader_checks: Dict[str, Any] = {}
    f_shaders_passed = 0
    for shader_name, exp_sha in sorted(PINNED_F_SHADERS_SHA256.items()):
        if f_shaders is None:
            chk = {"passed": False, "error": "F_SHADERS_UNAVAILABLE"}
        else:
            chk = verify_single_file(f_shaders / shader_name, exp_sha)
        f_shader_checks[shader_name] = chk
        if chk["passed"]:
            f_shaders_passed += 1

    all_top_ok = all(v["passed"] for v in top_checks.values())
    all_freeze_ok = len(freeze_audits) == 3 and all(v["passed"] for v in freeze_audits.values())
    all_shaders_ok = f_shaders_passed == len(PINNED_F_SHADERS_SHA256)
    overall_passed = (len(errors) == 0) and all_top_ok and all_freeze_ok and all_shaders_ok

    resolved_dirs = {
        "h1_dir": str(h1_dir_resolved) if h1_dir_resolved else None,
        "h2a_dir": str(h2a_exchange.parent) if h2a_exchange else None,
        "h2b_dir": str(h2b_cand.parent.parent) if h2b_cand else None,
        "f_dir": str(f_shaders.parent) if f_shaders else None,
    }

    report: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "tool": "fetch_pinned_inputs.py",
        "repo_root": str(repo_root),
        "cache_dir": str(cache_dir),
        "mode": args.mode,
        "pinned_commits": PINNED_COMMITS,
        "staging": staging_log,
        "resolved_dirs": resolved_dirs,
        "top_level_sha256_checks": top_checks,
        "freeze_manifest_audits": freeze_audits,
        "f_ship_npr_shader_checks": {
            "commit": PINNED_COMMITS["f_ship_npr"]["commit"],
            "checked": len(PINNED_F_SHADERS_SHA256),
            "passed": f_shaders_passed,
            "all_passed": all_shaders_ok,
            "files": f_shader_checks,
        },
        "errors": errors,
        "overall_passed": overall_passed,
    }

    if args.json_out is not None:
        out_path = args.json_out.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Clean summary to stdout
    print("=" * 76)
    print("Starfire-I Experiment 06 (H2 Compare) — Pinned Upstream Inputs Verification")
    print("=" * 76)
    print(f"  Repo root : {repo_root}")
    print(f"  Cache dir : {cache_dir} (mode={args.mode})")
    for k, chk in top_checks.items():
        tag = "PASS" if chk["passed"] else f"FAIL ({chk.get('error')})"
        sha_short = (chk.get("actual_sha256") or "none")[:16]
        print(f"  [PIN ] {k:46s} sha={sha_short}.. | {tag}")
    for k, fa in freeze_audits.items():
        tag = "PASS" if fa["passed"] else f"FAIL ({len(fa['manifest_failures'])} issues)"
        print(
            f"  [MAN ] {k + '/freeze.json':46s} "
            f"{fa['manifest_files_passed']:2d}/{fa['manifest_files_checked']:2d} files    | {tag}"
        )
    print(
        f"  [SHDR] {'exp_f_ship_npr/shaders (feb35f8)':46s} "
        f"{f_shaders_passed:2d}/{len(PINNED_F_SHADERS_SHA256):2d} shaders  | "
        f"{'PASS' if all_shaders_ok else 'FAIL'}"
    )
    if errors:
        print("  Errors:")
        for e in errors:
            print(f"    - {e}")
    print("-" * 76)
    print(f"  OVERALL PINNED INPUTS CHECK: {'PASS' if overall_passed else 'FAIL'}")
    if overall_passed and resolved_dirs["h2a_dir"] and resolved_dirs["h2b_dir"]:
        print(f"  Resolved --h1-dir  {resolved_dirs['h1_dir']}")
        print(f"  Resolved --h2a-dir {resolved_dirs['h2a_dir']}")
        print(f"  Resolved --h2b-dir {resolved_dirs['h2b_dir']}")
        print(f"  Resolved --f-dir   {resolved_dirs['f_dir']}")
    print("=" * 76)

    return 0 if overall_passed else 1


if __name__ == "__main__":
    sys.exit(main())
