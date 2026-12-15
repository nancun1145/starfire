#!/usr/bin/env python3
"""
Static HTTP Server for Starfire Experiment H4b (T8: Orbital Space Elevator — 10-Segment Instancing & Dual-Cascade Shadows).

Serves from the repository root (/home/antigravity/work_elevator_h4b/) so both:
  /exp_elevator_h4b/*         -> H4b web UI, JS modules, WebGL2 shaders, specs
  /exp_elevator_h4/assets/*   -> Read-only shared GLB prototypes & textures (ZERO duplicated binaries!)

Also supports --h4-dir <path> to mount an external read-only exp_elevator_h4 directory at /exp_elevator_h4/*.

Redirects:
  /, /web, /web/, /exp_elevator_h4b, /exp_elevator_h4b/, /exp_elevator_h4b/web, /exp_elevator_h4b/web/
    -> 302 redirect to /exp_elevator_h4b/web/index.html (preserving query string)
"""

from __future__ import annotations

import argparse
import http.server
import mimetypes
import os
import socketserver
from pathlib import Path
from urllib.parse import unquote, urlsplit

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


def make_handler(root_dir: Path, h4b_dir: Path, h4_dir: Path | None = None):
    root_resolved = root_dir.resolve()
    h4b_resolved = h4b_dir.resolve()
    h4_override_resolved = h4_dir.resolve() if h4_dir is not None else None

    class ElevatorH4bStaticHandler(http.server.SimpleHTTPRequestHandler):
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

        def _maybe_redirect_root(self) -> bool:
            parsed = urlsplit(self.path)
            if parsed.path in (
                "",
                "/",
                "/web",
                "/web/",
                "/exp_elevator_h4b",
                "/exp_elevator_h4b/",
                "/exp_elevator_h4b/web",
                "/exp_elevator_h4b/web/",
            ):
                target = "/exp_elevator_h4b/web/index.html"
                if parsed.query:
                    target = f"{target}?{parsed.query}"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return True
            return False

        def do_GET(self):
            if self._maybe_redirect_root():
                return
            super().do_GET()

        def do_HEAD(self):
            if self._maybe_redirect_root():
                return
            super().do_HEAD()

        def _resolve_under(self, base: Path, sub_rel: str) -> str:
            candidate = (base / sub_rel).resolve()
            try:
                candidate.relative_to(base)
            except ValueError:
                return str(base / "__forbidden__")
            return str(candidate)

        def translate_path(self, path: str) -> str:
            raw = unquote(urlsplit(path).path)
            rel = raw.lstrip("/")

            # Optional standalone override mapping /exp_elevator_h4/* -> --h4-dir
            if h4_override_resolved is not None and (
                rel == "exp_elevator_h4" or rel.startswith("exp_elevator_h4/")
            ):
                sub = rel[len("exp_elevator_h4") :].lstrip("/")
                return self._resolve_under(h4_override_resolved, sub)

            # Map /exp_elevator_h4b/* directly to h4b_dir (matches repo root normally and also works standalone)
            if rel == "exp_elevator_h4b" or rel.startswith("exp_elevator_h4b/"):
                sub = rel[len("exp_elevator_h4b") :].lstrip("/")
                return self._resolve_under(h4b_resolved, sub)

            # Default: serve cleanly from repo root (mounts /exp_elevator_h4/assets/* etc. read-only)
            return self._resolve_under(root_resolved, rel)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def log_message(self, fmt, *args):
            if os.environ.get("H4B_VERBOSE") or os.environ.get("H4_VERBOSE"):
                super().log_message(fmt, *args)

    return ElevatorH4bStaticHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    h4b_dir = Path(__file__).resolve().parents[1]
    root_dir = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description="Starfire H4b Orbital Space Elevator static server (mounts repo root + optional --h4-dir)"
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8140)
    ap.add_argument(
        "--h4-dir",
        default=None,
        help="Optional path to an external read-only exp_elevator_h4 directory mounted at /exp_elevator_h4/*",
    )
    args = ap.parse_args()

    h4_dir: Path | None = None
    if args.h4_dir:
        h4_dir = Path(args.h4_dir).expanduser().resolve()
        if not h4_dir.is_dir():
            raise SystemExit(f"[H4b-Elevator serve] ERROR: --h4-dir does not exist or is not a directory: {h4_dir}")

    effective_h4_dir = h4_dir if h4_dir is not None else (root_dir / "exp_elevator_h4")
    handler = make_handler(root_dir=root_dir, h4b_dir=h4b_dir, h4_dir=h4_dir)
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H4b-Elevator serve] root={root_dir} h4_dir={effective_h4_dir} "
            f"url=http://{args.host}:{args.port}/exp_elevator_h4b/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
