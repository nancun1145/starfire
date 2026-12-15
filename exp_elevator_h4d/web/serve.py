#!/usr/bin/env python3
"""
Static HTTP Server for Starfire Experiment H4d (Orbital Space Elevator — 10-Segment Scale + Tier B Ring Structure Integration).

Serves read-only upstream assets with ZERO binary duplication:
  /exp_elevator_h4d/*  -> exp_elevator_h4d/ (H4d web UI, shaders, specs, tools, deliverables)
  /exp_elevator_h4b/*  -> --h4b-dir or <repo_root>/exp_elevator_h4b
  /exp_elevator_h4/*   -> --h4-dir  or <repo_root>/exp_elevator_h4
  /exp_elevator_h4c/*  -> auto-search order:
                            1) --h4c-dir (if specified and exists)
                            2) <repo_root>/exp_elevator_h4c (if exists)
                            3) <repo_root>/../upstream_refs/h4c_c73b071/exp_elevator_h4c (if exists)
                            4) otherwise returns HTTP 404 cleanly (supports missing-upstream fallback testing)

Security / Fault-Map Guard:
  NEVER serves coupling_ring_fail_climber_shadow_1024.png (returns HTTP 403 Forbidden).

Redirects:
  /, /web, /web/, /exp_elevator_h4d, /exp_elevator_h4d/, /exp_elevator_h4d/web, /exp_elevator_h4d/web/
    -> 302 redirect to /exp_elevator_h4d/web/index.html (preserving query string)
"""

from __future__ import annotations

import argparse
import http.server
import mimetypes
import os
import posixpath
import socketserver
import sys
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

FORBIDDEN_FILENAMES = (
    "coupling_ring_fail_climber_shadow_1024.png",
)


def resolve_h4c_dir(root_dir: Path, cli_h4c_dir: str | None, disable_h4c: bool = False) -> Path | None:
    if disable_h4c:
        return None
    if cli_h4c_dir is not None:
        if not cli_h4c_dir.strip():
            return None
        cand = Path(cli_h4c_dir).expanduser().resolve()
        if cand.is_dir():
            return cand
        print(
            f"[H4d-Elevator serve] WARNING: --h4c-dir does not exist ({cand}); /exp_elevator_h4c/* will return 404.",
            file=sys.stderr,
            flush=True,
        )
        return None

    in_repo = (root_dir / "exp_elevator_h4c").resolve()
    if in_repo.is_dir():
        return in_repo

    upstream_ref = (root_dir.parent / "upstream_refs" / "h4c_c73b071" / "exp_elevator_h4c").resolve()
    if upstream_ref.is_dir():
        return upstream_ref

    return None


def make_handler(
    root_dir: Path,
    h4d_dir: Path,
    h4b_dir: Path | None = None,
    h4_dir: Path | None = None,
    h4c_dir: Path | None = None,
):
    root_resolved = root_dir.resolve()
    h4d_resolved = h4d_dir.resolve()
    h4b_resolved = h4b_dir.resolve() if h4b_dir is not None else (root_resolved / "exp_elevator_h4b").resolve()
    h4_resolved = h4_dir.resolve() if h4_dir is not None else (root_resolved / "exp_elevator_h4").resolve()
    h4c_resolved = h4c_dir.resolve() if h4c_dir is not None else None

    class ElevatorH4dStaticHandler(http.server.SimpleHTTPRequestHandler):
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

        def _is_forbidden_fault_map(self, req_path: str) -> bool:
            raw = urlsplit(req_path).path
            decoded = unquote(unquote(raw)).replace("\\", "/").lower()
            base = posixpath.basename(decoded.rstrip("/"))
            for name in FORBIDDEN_FILENAMES:
                if base == name or name in decoded:
                    return True
            return False

        def _is_missing_h4c_request(self, req_path: str) -> bool:
            if h4c_resolved is not None:
                return False
            raw = unquote(urlsplit(req_path).path).lstrip("/")
            return raw == "exp_elevator_h4c" or raw.startswith("exp_elevator_h4c/")

        def _maybe_intercept(self, head_only: bool = False) -> bool:
            if self._is_forbidden_fault_map(self.path):
                body = b"403 Forbidden: fault map coupling_ring_fail_climber_shadow_1024.png is strictly blocked in H4d.\n"
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return True

            if self._is_missing_h4c_request(self.path):
                body = b"404 Not Found: exp_elevator_h4c upstream directory is not mounted.\n"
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
                "/exp_elevator_h4d",
                "/exp_elevator_h4d/",
                "/exp_elevator_h4d/web",
                "/exp_elevator_h4d/web/",
            ):
                target = "/exp_elevator_h4d/web/index.html"
                if parsed.query:
                    target = f"{target}?{parsed.query}"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return True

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
            cleaned = posixpath.normpath("/" + sub_rel.replace("\\", "/")).lstrip("/")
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

            if rel == "exp_elevator_h4d" or rel.startswith("exp_elevator_h4d/"):
                sub = rel[len("exp_elevator_h4d") :].lstrip("/")
                return self._resolve_under(h4d_resolved, sub)

            if rel == "exp_elevator_h4b" or rel.startswith("exp_elevator_h4b/"):
                sub = rel[len("exp_elevator_h4b") :].lstrip("/")
                return self._resolve_under(h4b_resolved, sub)

            if rel == "exp_elevator_h4" or rel.startswith("exp_elevator_h4/"):
                sub = rel[len("exp_elevator_h4") :].lstrip("/")
                return self._resolve_under(h4_resolved, sub)

            if rel == "exp_elevator_h4c" or rel.startswith("exp_elevator_h4c/"):
                if h4c_resolved is None:
                    return str(h4d_resolved / "__missing_h4c__")
                sub = rel[len("exp_elevator_h4c") :].lstrip("/")
                return self._resolve_under(h4c_resolved, sub)

            return self._resolve_under(root_resolved, rel)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def log_message(self, fmt, *args):
            if os.environ.get("H4D_VERBOSE") or os.environ.get("H4B_VERBOSE") or os.environ.get("H4_VERBOSE"):
                super().log_message(fmt, *args)

    return ElevatorH4dStaticHandler


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    h4d_dir = Path(__file__).resolve().parents[1]
    root_dir = Path(__file__).resolve().parents[2]

    ap = argparse.ArgumentParser(
        description="Starfire H4d Orbital Space Elevator static server (mounts H4d, H4b, H4, and optional H4c read-only)"
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8150)
    ap.add_argument(
        "--h4b-dir",
        default=None,
        help="Optional path to read-only exp_elevator_h4b directory mounted at /exp_elevator_h4b/*",
    )
    ap.add_argument(
        "--h4-dir",
        default=None,
        help="Optional path to read-only exp_elevator_h4 directory mounted at /exp_elevator_h4/*",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional path to read-only exp_elevator_h4c directory mounted at /exp_elevator_h4c/*",
    )
    ap.add_argument(
        "--disable-h4c",
        action="store_true",
        help="Force /exp_elevator_h4c/* to return 404 (for missing-upstream fallback verification)",
    )
    args = ap.parse_args()

    h4b_dir: Path | None = None
    if args.h4b_dir:
        h4b_dir = Path(args.h4b_dir).expanduser().resolve()
        if not h4b_dir.is_dir():
            raise SystemExit(f"[H4d-Elevator serve] ERROR: --h4b-dir does not exist or is not a directory: {h4b_dir}")

    h4_dir: Path | None = None
    if args.h4_dir:
        h4_dir = Path(args.h4_dir).expanduser().resolve()
        if not h4_dir.is_dir():
            raise SystemExit(f"[H4d-Elevator serve] ERROR: --h4-dir does not exist or is not a directory: {h4_dir}")

    h4c_dir = resolve_h4c_dir(root_dir=root_dir, cli_h4c_dir=args.h4c_dir, disable_h4c=args.disable_h4c)

    effective_h4b = h4b_dir if h4b_dir is not None else (root_dir / "exp_elevator_h4b")
    effective_h4 = h4_dir if h4_dir is not None else (root_dir / "exp_elevator_h4")
    handler = make_handler(
        root_dir=root_dir,
        h4d_dir=h4d_dir,
        h4b_dir=h4b_dir,
        h4_dir=h4_dir,
        h4c_dir=h4c_dir,
    )
    with ReusableTCPServer((args.host, args.port), handler) as httpd:
        print(
            f"[H4d-Elevator serve] root={root_dir} h4d_dir={h4d_dir} h4b_dir={effective_h4b} "
            f"h4_dir={effective_h4} h4c_dir={h4c_dir if h4c_dir is not None else 'NONE(404)'} "
            f"url=http://{args.host}:{args.port}/exp_elevator_h4d/web/index.html",
            flush=True,
        )
        httpd.serve_forever()


if __name__ == "__main__":
    main()
