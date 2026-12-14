#!/usr/bin/env python3
"""
Static HTTP Server for Starfire 06 H2 Real-Time Comparison Workbench.

Mounts:
  /            -> repo root (exp_orbit_station_h1/, assets/maps/, exp_orbit_h2_compare/)
  /_ref_h2a/*  -> read-only 03 H2A directory (commit 443d8d0)
  /_ref_h2b/*  -> read-only 04 H2B directory (commit fe8a59e)

This avoids copying unknown-license Hunyuan models/textures (R_transfer, G_cleaned)
into exp_orbit_h2_compare/ while enabling live in-browser & headless comparison.
"""

import argparse
import http.server
import mimetypes
import os
import socketserver
from pathlib import Path
from urllib.parse import unquote

mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/plain", ".glsl")


def resolve_default_ref(compare_root: Path, cache_sub: str, fallback_sibling: str) -> Path:
    c1 = compare_root / ".pinned_inputs" / cache_sub
    if c1.exists():
        return c1
    c2 = compare_root.parents[1] / fallback_sibling / cache_sub
    if c2.exists():
        return c2
    return c1


def make_handler(repo_root: Path, h2a_dir: Path, h2b_dir: Path):
    class MultiMountHandler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path: str) -> str:
            raw = unquote(path.split("?", 1)[0].split("#", 1)[0])
            if raw.startswith("/_ref_h2a/"):
                rel = raw[len("/_ref_h2a/"):].lstrip("/")
                return str((h2a_dir / rel).resolve())
            if raw.startswith("/_ref_h2b/"):
                rel = raw[len("/_ref_h2b/"):].lstrip("/")
                return str((h2b_dir / rel).resolve())
            rel = raw.lstrip("/")
            return str((repo_root / rel).resolve())

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def log_message(self, fmt, *args):
            if os.environ.get("H2C_VERBOSE"):
                super().log_message(fmt, *args)

    return MultiMountHandler


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def main():
    compare_root = Path(__file__).resolve().parents[1]
    repo_root = compare_root.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8126)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--h2a-dir", default=os.environ.get("H2C_H2A_DIR", ""))
    ap.add_argument("--h2b-dir", default=os.environ.get("H2C_H2B_DIR", ""))
    args = ap.parse_args()

    h2a_dir = Path(args.h2a_dir).resolve() if args.h2a_dir else resolve_default_ref(compare_root, "exp_orbit_h2a", "ref_h2a_443d8d0")
    h2b_dir = Path(args.h2b_dir).resolve() if args.h2b_dir else resolve_default_ref(compare_root, "exp_orbit_h2b", "ref_h2b_fe8a59e")

    handler = make_handler(repo_root, h2a_dir, h2b_dir)
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H2-Compare serve] repo={repo_root} h2a={h2a_dir} h2b={h2b_dir} "
            f"url=http://{args.host}:{args.port}/exp_orbit_h2_compare/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
