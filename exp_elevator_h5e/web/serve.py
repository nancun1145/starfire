#!/usr/bin/env python3
"""
Multi-Mount Static HTTP Server for Starfire Experiment H5e
(Cold-Start Optimization: Shader Variant Split + Parallel Prewarm + Web Worker GLB/Bitmap Decode,
and Read-Only H7 Dynamic-Static Coastal Launch Overlay Integration).

Serves H5e (self) and ALL 12 read-only upstream directories with ZERO binary duplication (13 mounts total):
  /exp_elevator_h5e/*  -> exp_elevator_h5e/ (H5e web UI, workers, shaders, specs, tools, deliverables)
  /exp_elevator_h5d/*  -> --h5d-dir or <repo_root>/exp_elevator_h5d
  /exp_elevator_h5c/*  -> --h5c-dir or <repo_root>/exp_elevator_h5c
  /exp_elevator_h5b/*  -> --h5b-dir or <repo_root>/exp_elevator_h5b
  /exp_elevator_h4d/*  -> --h4d-dir or <repo_root>/exp_elevator_h4d
  /exp_elevator_h4b/*  -> --h4b-dir or <repo_root>/exp_elevator_h4b
  /exp_elevator_h4/*   -> --h4-dir  or <repo_root>/exp_elevator_h4
  /exp_elevator_h4c/*  -> auto-search order:
                            1) --h4c-dir (if specified and exists; skipped if --disable-h4c)
                            2) <repo_root>/exp_elevator_h4c
                            3) <repo_root>/../upstream_refs/h4c_c73b071/exp_elevator_h4c
                            4) otherwise returns HTTP 404 cleanly
  /exp_elevator_h5/*   -> auto-search order:
                            1) --h5-dir (skipped if --disable-h5)
                            2) <repo_root>/exp_elevator_h5
                            3) <repo_root>/../upstream_refs/h5_f2287c4/exp_elevator_h5
                            4) otherwise returns HTTP 404 cleanly
  /exp_elevator_h6/*   -> auto-search order:
                            1) --h6-dir (skipped if --disable-h6)
                            2) <repo_root>/exp_elevator_h6
                            3) <repo_root>/../upstream_refs/h6_630eb63/exp_elevator_h6
                            4) otherwise returns HTTP 404 cleanly
  /exp_elevator_h6b/*  -> auto-search order:
                            1) --h6b-dir (skipped if --disable-h6b)
                            2) <repo_root>/exp_elevator_h6b
                            3) <repo_root>/../upstream_refs/h6b_3fce90c/exp_elevator_h6b
                            4) otherwise returns HTTP 404 cleanly
  /exp_gpu_bench_hw/*  -> auto-search order:
                            1) --hw-bench-dir (skipped if --disable-hw-bench)
                            2) <repo_root>/exp_gpu_bench_hw
                            3) <repo_root>/../upstream_refs/hw_bench_3532398/exp_gpu_bench_hw
                            4) otherwise returns HTTP 404 cleanly
  /exp_elevator_h7/*   -> auto-search order:
                            1) --h7-dir (skipped if --disable-h7)
                            2) <repo_root>/exp_elevator_h7
                            3) <repo_root>/../upstream_refs/h7_587c8df/exp_elevator_h7
                            4) otherwise returns HTTP 404 cleanly (supports missing-H7 fallback testing)

Security / Fault-Map Guard:
  NEVER serves coupling_ring_fail_climber_shadow_1024.png (returns HTTP 403 Forbidden on GET and HEAD).

Worker MIME Integrity:
  Explicitly serves `.js` and `.mjs` (including `h5e_glb_worker.js`) as `application/javascript; charset=utf-8`
  so Web Workers instantiate cleanly with zero MIME errors across Chromium/Firefox/Safari.

Deterministic Slow-Network Delay Simulation (Non-Blocking via ThreadingMixIn):
  --default-asset-delay-ms <int> (default 0, clamped [0, 10000])
  Per-request query parameter ?delay_ms=<int> (clamped [0, 10000])
  Sleeps delay_ms / 1000.0 before serving .glb, .webp, .png, or .json responses (including H7 ROI PNGs/manifests,
  H6b PNGs & HW JSON) and attaches response headers:
    X-H5e-Simulated-Delay-Ms: <ms>
    X-H5d-Simulated-Delay-Ms: <ms>

Redirects (query-preserving 302):
  /, /web, /web/, /exp_elevator_h5e, /exp_elevator_h5e/, /exp_elevator_h5e/web, /exp_elevator_h5e/web/
    -> /exp_elevator_h5e/web/index.html
"""

from __future__ import annotations

import argparse
import http.server
import mimetypes
import os
import posixpath
import socketserver
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("model/gltf+json", ".gltf")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/plain", ".glsl")
mimetypes.add_type("text/plain", ".vert")
mimetypes.add_type("text/plain", ".frag")
mimetypes.add_type("text/html", ".html")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("image/jpeg", ".jpeg")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("application/wasm", ".wasm")

FORBIDDEN_FILENAMES = (
    "coupling_ring_fail_climber_shadow_1024.png",
)

DELAYED_ASSET_EXTS = (".glb", ".webp", ".png", ".json")
MAX_DELAY_MS = 10000


def clamp_delay_ms(value: int) -> int:
    if value < 0:
        return 0
    if value > MAX_DELAY_MS:
        return MAX_DELAY_MS
    return value


def is_forbidden_fault_map_path(req_path: str) -> bool:
    raw = urlsplit(req_path).path
    decoded = unquote(unquote(raw)).replace("\\", "/").lower()
    base = posixpath.basename(decoded.rstrip("/"))
    for name in FORBIDDEN_FILENAMES:
        if base == name or name in decoded:
            return True
    return False


def _resolve_optional_upstream(
    root_dir: Path,
    cli_dir: str | None,
    disable: bool,
    dir_name: str,
    ref_folder: str,
    cli_flag_name: str,
) -> Path | None:
    if disable:
        return None
    if cli_dir is not None:
        if not cli_dir.strip():
            return None
        cand = Path(cli_dir).expanduser().resolve()
        if cand.is_dir():
            return cand
        print(
            f"[H5e-ColdStartAndLiveLaunch serve] WARNING: {cli_flag_name} does not exist ({cand}); /{dir_name}/* will return 404.",
            file=sys.stderr,
            flush=True,
        )
        return None

    in_repo = (root_dir / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo

    upstream_ref = (root_dir.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref

    return None


def resolve_h4c_dir(root_dir: Path, cli_h4c_dir: str | None, disable_h4c: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_h4c_dir,
        disable=disable_h4c,
        dir_name="exp_elevator_h4c",
        ref_folder="h4c_c73b071",
        cli_flag_name="--h4c-dir",
    )


def resolve_h5_dir(root_dir: Path, cli_h5_dir: str | None, disable_h5: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_h5_dir,
        disable=disable_h5,
        dir_name="exp_elevator_h5",
        ref_folder="h5_f2287c4",
        cli_flag_name="--h5-dir",
    )


def resolve_h6_dir(root_dir: Path, cli_h6_dir: str | None, disable_h6: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_h6_dir,
        disable=disable_h6,
        dir_name="exp_elevator_h6",
        ref_folder="h6_630eb63",
        cli_flag_name="--h6-dir",
    )


def resolve_h6b_dir(root_dir: Path, cli_h6b_dir: str | None, disable_h6b: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_h6b_dir,
        disable=disable_h6b,
        dir_name="exp_elevator_h6b",
        ref_folder="h6b_3fce90c",
        cli_flag_name="--h6b-dir",
    )


def resolve_hw_bench_dir(root_dir: Path, cli_hw_bench_dir: str | None, disable_hw_bench: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_hw_bench_dir,
        disable=disable_hw_bench,
        dir_name="exp_gpu_bench_hw",
        ref_folder="hw_bench_3532398",
        cli_flag_name="--hw-bench-dir",
    )


def resolve_h7_dir(root_dir: Path, cli_h7_dir: str | None, disable_h7: bool = False) -> Path | None:
    return _resolve_optional_upstream(
        root_dir=root_dir,
        cli_dir=cli_h7_dir,
        disable=disable_h7,
        dir_name="exp_elevator_h7",
        ref_folder="h7_587c8df",
        cli_flag_name="--h7-dir",
    )


def make_handler(
    root_dir: Path,
    h5e_dir: Path,
    h5d_dir: Path | None = None,
    h5c_dir: Path | None = None,
    h5b_dir: Path | None = None,
    h4d_dir: Path | None = None,
    h4b_dir: Path | None = None,
    h4_dir: Path | None = None,
    h4c_dir: Path | None = None,
    h5_dir: Path | None = None,
    h6_dir: Path | None = None,
    h6b_dir: Path | None = None,
    hw_bench_dir: Path | None = None,
    h7_dir: Path | None = None,
    default_asset_delay_ms: int = 0,
):
    root_resolved = root_dir.resolve()
    h5e_resolved = h5e_dir.resolve()
    h5d_resolved = h5d_dir.resolve() if h5d_dir is not None else (root_resolved / "exp_elevator_h5d").resolve()
    h5c_resolved = h5c_dir.resolve() if h5c_dir is not None else (root_resolved / "exp_elevator_h5c").resolve()
    h5b_resolved = h5b_dir.resolve() if h5b_dir is not None else (root_resolved / "exp_elevator_h5b").resolve()
    h4d_resolved = h4d_dir.resolve() if h4d_dir is not None else (root_resolved / "exp_elevator_h4d").resolve()
    h4b_resolved = h4b_dir.resolve() if h4b_dir is not None else (root_resolved / "exp_elevator_h4b").resolve()
    h4_resolved = h4_dir.resolve() if h4_dir is not None else (root_resolved / "exp_elevator_h4").resolve()
    h4c_resolved = h4c_dir.resolve() if h4c_dir is not None else None
    h5_resolved = h5_dir.resolve() if h5_dir is not None else None
    h6_resolved = h6_dir.resolve() if h6_dir is not None else None
    h6b_resolved = h6b_dir.resolve() if h6b_dir is not None else None
    hw_bench_resolved = hw_bench_dir.resolve() if hw_bench_dir is not None else None
    h7_resolved = h7_dir.resolve() if h7_dir is not None else None
    default_delay = clamp_delay_ms(int(default_asset_delay_ms))

    # Ordered longest-prefix-first so exp_elevator_h6b matches before exp_elevator_h6, etc.
    mount_table: list[tuple[str, Path | None]] = [
        ("exp_elevator_h5e", h5e_resolved),
        ("exp_elevator_h5d", h5d_resolved),
        ("exp_elevator_h5c", h5c_resolved),
        ("exp_elevator_h5b", h5b_resolved),
        ("exp_elevator_h4d", h4d_resolved),
        ("exp_elevator_h4c", h4c_resolved),
        ("exp_elevator_h4b", h4b_resolved),
        ("exp_elevator_h6b", h6b_resolved),
        ("exp_gpu_bench_hw", hw_bench_resolved),
        ("exp_elevator_h4", h4_resolved),
        ("exp_elevator_h5", h5_resolved),
        ("exp_elevator_h6", h6_resolved),
        ("exp_elevator_h7", h7_resolved),
    ]

    class ElevatorH5eStaticHandler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".glb": "model/gltf-binary",
            ".gltf": "model/gltf+json",
            ".webp": "image/webp",
            ".js": "application/javascript; charset=utf-8",
            ".mjs": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".glsl": "text/plain; charset=utf-8",
            ".vert": "text/plain; charset=utf-8",
            ".frag": "text/plain; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".svg": "image/svg+xml",
            ".mp4": "video/mp4",
            ".wasm": "application/wasm",
            ".txt": "text/plain; charset=utf-8",
            ".md": "text/markdown; charset=utf-8",
        }

        def guess_type(self, path: str) -> str:
            # Guarantee explicit MIME type for Web Workers (.js / .mjs) regardless of OS mimetypes DB
            ext = posixpath.splitext(path)[1].lower()
            if ext in (".js", ".mjs"):
                return "application/javascript; charset=utf-8"
            if ext in self.extensions_map:
                return self.extensions_map[ext]
            return super().guess_type(path)

        def _is_forbidden_fault_map(self, req_path: str) -> bool:
            return is_forbidden_fault_map_path(req_path)

        def _is_missing_mount_request(self, req_path: str) -> str | None:
            raw = unquote(urlsplit(req_path).path).lstrip("/")
            for mount_name, mount_root in mount_table:
                if raw == mount_name or raw.startswith(mount_name + "/"):
                    return mount_name if mount_root is None else None
            return None

        def _compute_asset_delay_ms(self, req_path: str) -> int | None:
            parsed = urlsplit(req_path)
            clean_path = unquote(parsed.path).lower()
            if not any(clean_path.endswith(ext) for ext in DELAYED_ASSET_EXTS):
                return None

            delay_ms = default_delay
            if parsed.query:
                qs = parse_qs(parsed.query, keep_blank_values=False)
                raw_vals = qs.get("delay_ms")
                if raw_vals:
                    try:
                        delay_ms = clamp_delay_ms(int(raw_vals[0]))
                    except (ValueError, TypeError):
                        delay_ms = default_delay
            return delay_ms

        def _maybe_intercept(self, head_only: bool = False) -> bool:
            self._simulated_delay_ms: int | None = None

            if self._is_forbidden_fault_map(self.path):
                body = b"403 Forbidden: fault map coupling_ring_fail_climber_shadow_1024.png is strictly blocked in H5e.\n"
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return True

            missing_mount = self._is_missing_mount_request(self.path)
            if missing_mount is not None:
                body = f"404 Not Found: {missing_mount} upstream directory is not mounted.\n".encode("utf-8")
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return True

            parsed = urlsplit(self.path)
            if parsed.path in (
                "",
                "/",
                "/web",
                "/web/",
                "/exp_elevator_h5e",
                "/exp_elevator_h5e/",
                "/exp_elevator_h5e/web",
                "/exp_elevator_h5e/web/",
            ):
                target = "/exp_elevator_h5e/web/index.html"
                if parsed.query:
                    target = f"{target}?{parsed.query}"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return True

            delay_ms = self._compute_asset_delay_ms(self.path)
            if delay_ms is not None:
                self._simulated_delay_ms = delay_ms
                if delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)

            return False

        def do_GET(self):
            if self._maybe_intercept(head_only=False):
                return
            super().do_GET()

        def do_HEAD(self):
            if self._maybe_intercept(head_only=True):
                return
            super().do_HEAD()

        def _resolve_under(self, base: Path, sub_rel: str) -> str:
            normalized_slashes = sub_rel.replace("\\", "/")
            raw_parts = [p for p in normalized_slashes.split("/") if p]
            if ".." in raw_parts:
                return str(base / "__forbidden__")
            cleaned = posixpath.normpath("/" + normalized_slashes).lstrip("/")
            if cleaned == ".":
                cleaned = ""
            candidate = (base / cleaned).resolve()
            try:
                candidate.relative_to(base)
            except ValueError:
                return str(base / "__forbidden__")
            return str(candidate)

        def translate_path(self, path: str) -> str:
            raw = unquote(urlsplit(path).path)
            rel = raw.lstrip("/")

            for mount_name, mount_root in mount_table:
                if rel == mount_name or rel.startswith(mount_name + "/"):
                    if mount_root is None:
                        return str(h5e_resolved / f"__missing_{mount_name}__")
                    sub = rel[len(mount_name):].lstrip("/")
                    return self._resolve_under(mount_root, sub)

            return self._resolve_under(root_resolved, rel)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            sim_delay = getattr(self, "_simulated_delay_ms", None)
            if sim_delay is not None:
                self.send_header("X-H5e-Simulated-Delay-Ms", str(sim_delay))
                self.send_header("X-H5d-Simulated-Delay-Ms", str(sim_delay))
            super().end_headers()

        def log_message(self, fmt, *args):
            if (
                os.environ.get("H5E_VERBOSE")
                or os.environ.get("H5D_VERBOSE")
                or os.environ.get("H5C_VERBOSE")
                or os.environ.get("H5B_VERBOSE")
                or os.environ.get("H4D_VERBOSE")
            ):
                super().log_message(fmt, *args)

    return ElevatorH5eStaticHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _resolve_required_cli_dir(cli_val: str | None, flag: str) -> Path | None:
    if not cli_val:
        return None
    cand = Path(cli_val).expanduser().resolve()
    if not cand.is_dir():
        raise SystemExit(
            f"[H5e-ColdStartAndLiveLaunch serve] ERROR: {flag} does not exist or is not a directory: {cand}"
        )
    return cand


def main() -> None:
    h5e_dir = Path(__file__).resolve().parents[1]
    root_dir = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description=(
            "Starfire H5e Cold-Start Optimization & H7 Live Coastal Launch static server "
            "(mounts H5e + 12 read-only upstreams: H5d, H5c, H5b, H4d, H4b, H4, H4c, H5, H6, H6b, "
            "exp_gpu_bench_hw, H7 with non-blocking ?delay_ms=<ms> simulation, Worker JS MIME, "
            "and strict HTTP 403 fault-map block)"
        )
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8190)
    ap.add_argument("--h5d-dir", default=None, help="Optional path to read-only exp_elevator_h5d")
    ap.add_argument("--h5c-dir", default=None, help="Optional path to read-only exp_elevator_h5c")
    ap.add_argument("--h5b-dir", default=None, help="Optional path to read-only exp_elevator_h5b")
    ap.add_argument("--h4d-dir", default=None, help="Optional path to read-only exp_elevator_h4d")
    ap.add_argument("--h4b-dir", default=None, help="Optional path to read-only exp_elevator_h4b")
    ap.add_argument("--h4-dir", default=None, help="Optional path to read-only exp_elevator_h4")
    ap.add_argument("--h4c-dir", default=None, help="Optional path to read-only exp_elevator_h4c")
    ap.add_argument("--disable-h4c", action="store_true", help="Force /exp_elevator_h4c/* to return 404")
    ap.add_argument("--h5-dir", default=None, help="Optional path to read-only exp_elevator_h5")
    ap.add_argument("--disable-h5", action="store_true", help="Force /exp_elevator_h5/* to return 404")
    ap.add_argument("--h6-dir", default=None, help="Optional path to read-only exp_elevator_h6")
    ap.add_argument("--disable-h6", action="store_true", help="Force /exp_elevator_h6/* to return 404")
    ap.add_argument("--h6b-dir", default=None, help="Optional path to read-only exp_elevator_h6b")
    ap.add_argument("--disable-h6b", action="store_true", help="Force /exp_elevator_h6b/* to return 404")
    ap.add_argument("--hw-bench-dir", default=None, help="Optional path to read-only exp_gpu_bench_hw")
    ap.add_argument("--disable-hw-bench", action="store_true", help="Force /exp_gpu_bench_hw/* to return 404")
    ap.add_argument("--h7-dir", default=None, help="Optional path to read-only exp_elevator_h7")
    ap.add_argument("--disable-h7", action="store_true", help="Force /exp_elevator_h7/* to return 404")
    ap.add_argument(
        "--default-asset-delay-ms",
        type=int,
        default=0,
        help="Default artificial delay in ms (clamped [0, 10000]) before serving .glb/.webp/.png/.json responses",
    )
    args = ap.parse_args()

    h5d_dir = _resolve_required_cli_dir(args.h5d_dir, "--h5d-dir")
    h5c_dir = _resolve_required_cli_dir(args.h5c_dir, "--h5c-dir")
    h5b_dir = _resolve_required_cli_dir(args.h5b_dir, "--h5b-dir")
    h4d_dir = _resolve_required_cli_dir(args.h4d_dir, "--h4d-dir")
    h4b_dir = _resolve_required_cli_dir(args.h4b_dir, "--h4b-dir")
    h4_dir = _resolve_required_cli_dir(args.h4_dir, "--h4-dir")

    h4c_dir = resolve_h4c_dir(root_dir=root_dir, cli_h4c_dir=args.h4c_dir, disable_h4c=args.disable_h4c)
    h5_dir = resolve_h5_dir(root_dir=root_dir, cli_h5_dir=args.h5_dir, disable_h5=args.disable_h5)
    h6_dir = resolve_h6_dir(root_dir=root_dir, cli_h6_dir=args.h6_dir, disable_h6=args.disable_h6)
    h6b_dir = resolve_h6b_dir(root_dir=root_dir, cli_h6b_dir=args.h6b_dir, disable_h6b=args.disable_h6b)
    hw_bench_dir = resolve_hw_bench_dir(
        root_dir=root_dir,
        cli_hw_bench_dir=args.hw_bench_dir,
        disable_hw_bench=args.disable_hw_bench,
    )
    h7_dir = resolve_h7_dir(root_dir=root_dir, cli_h7_dir=args.h7_dir, disable_h7=args.disable_h7)
    clamped_delay = clamp_delay_ms(args.default_asset_delay_ms)

    handler = make_handler(
        root_dir=root_dir,
        h5e_dir=h5e_dir,
        h5d_dir=h5d_dir,
        h5c_dir=h5c_dir,
        h5b_dir=h5b_dir,
        h4d_dir=h4d_dir,
        h4b_dir=h4b_dir,
        h4_dir=h4_dir,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        h6b_dir=h6b_dir,
        hw_bench_dir=hw_bench_dir,
        h7_dir=h7_dir,
        default_asset_delay_ms=clamped_delay,
    )
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H5e-ColdStartAndLiveLaunch serve] root={root_dir} h5e_dir={h5e_dir} "
            f"h5d_dir={h5d_dir or (root_dir / 'exp_elevator_h5d')} "
            f"h5c_dir={h5c_dir or (root_dir / 'exp_elevator_h5c')} "
            f"h5b_dir={h5b_dir or (root_dir / 'exp_elevator_h5b')} "
            f"h4d_dir={h4d_dir or (root_dir / 'exp_elevator_h4d')} "
            f"h4b_dir={h4b_dir or (root_dir / 'exp_elevator_h4b')} "
            f"h4_dir={h4_dir or (root_dir / 'exp_elevator_h4')} "
            f"h4c_dir={h4c_dir if h4c_dir is not None else 'NONE(404)'} "
            f"h5_dir={h5_dir if h5_dir is not None else 'NONE(404)'} "
            f"h6_dir={h6_dir if h6_dir is not None else 'NONE(404)'} "
            f"h6b_dir={h6b_dir if h6b_dir is not None else 'NONE(404)'} "
            f"hw_bench_dir={hw_bench_dir if hw_bench_dir is not None else 'NONE(404)'} "
            f"h7_dir={h7_dir if h7_dir is not None else 'NONE(404)'} "
            f"default_asset_delay_ms={clamped_delay} "
            f"url=http://{args.host}:{args.port}/exp_elevator_h5e/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
