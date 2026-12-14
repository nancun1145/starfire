#!/usr/bin/env python3
"""
Standalone Static HTTP Server for Starfire Experiment H4 (T8: Orbital Space Elevator).

Serves exp_elevator_h4/ directly with zero external ref mounts:
  /                  -> 302 redirect to /web/index.html
  /web/*             -> web UI, JS modules, WebGL2 shaders
  /assets/*          -> self-contained formal/CE GLB prototypes & textures
  /elevator_spec.json -> canonical H4 experiment specification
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
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/plain", ".glsl")
mimetypes.add_type("text/html", ".html")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("image/jpeg", ".jpeg")
mimetypes.add_type("video/mp4", ".mp4")


def make_handler(root_dir: Path):
    root_resolved = root_dir.resolve()

    class ElevatorStaticHandler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".glb": "model/gltf-binary",
            ".webp": "image/webp",
            ".js": "application/javascript",
            ".json": "application/json",
            ".glsl": "text/plain; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".mp4": "video/mp4",
        }

        def _maybe_redirect_root(self) -> bool:
            parsed = urlsplit(self.path)
            if parsed.path in ("", "/", "/web", "/web/"):
                target = "/web/index.html"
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

        def translate_path(self, path: str) -> str:
            raw = unquote(urlsplit(path).path)
            rel = raw.lstrip("/")
            candidate = (root_resolved / rel).resolve()
            try:
                candidate.relative_to(root_resolved)
            except ValueError:
                return str(root_resolved / "__forbidden__")
            return str(candidate)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def log_message(self, fmt, *args):
            if os.environ.get("H4_VERBOSE"):
                super().log_message(fmt, *args)

    return ElevatorStaticHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    root_dir = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description="Starfire H4 Orbital Space Elevator static server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8128)
    args = ap.parse_args()

    handler = make_handler(root_dir)
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H4-Elevator serve] root={root_dir} url=http://{args.host}:{args.port}/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
