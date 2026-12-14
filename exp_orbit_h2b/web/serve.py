#!/usr/bin/env python3
"""
Local static HTTP server for Starfire H2B WebGL2 PBR Probe & Assembly Viewer.
Serves the repo working copy root so relative paths reach:
  - /exp_orbit_station_h1/*
  - /exp_orbit_h2b/*
  - /assets/*
  - /exp_orbit_h2a/* (mounted read-only from --h2a-root if outside current worktree!)
"""

import argparse
import http.server
import mimetypes
import os
import socketserver
from pathlib import Path

mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".json")


def make_handler(repo_root: Path, h2a_root: Path | None):
    class H2BHandler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path: str) -> str:
            clean = path.split("?", 1)[0].split("#", 1)[0]
            if h2a_root is not None and (clean == "/exp_orbit_h2a" or clean.startswith("/exp_orbit_h2a/")):
                rel = clean[len("/exp_orbit_h2a"):].lstrip("/")
                return str((h2a_root / rel).resolve())
            return super().translate_path(path)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def log_message(self, format, *args):
            if os.environ.get("H2B_SERVER_VERBOSE"):
                super().log_message(format, *args)

    return H2BHandler


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8124)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--h2a-root",
        type=Path,
        default=Path("/home/antigravity/nancun1145/starfire/exp_orbit_h2a"),
        help="Read-only mount path for upstream 03 exp_orbit_h2a/ assets",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    h2a_root = args.h2a_root if (args.h2a_root and args.h2a_root.exists()) else None
    os.chdir(repo_root)
    handler = make_handler(repo_root, h2a_root)
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H2B serve] root={repo_root} h2a_ro={h2a_root} url=http://{args.host}:{args.port}/exp_orbit_h2b/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
