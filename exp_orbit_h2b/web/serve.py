#!/usr/bin/env python3
"""
Local static HTTP server for Starfire H2B WebGL2 PBR Probe & Assembly Viewer.
Serves the repo working copy root (/home/antigravity/work_orbit_h2b) so relative
paths reach both ../exp_orbit_station_h1/* and exp_orbit_h2b/*.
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


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def log_message(self, format, *args):
        # Quiet unless verbose
        if os.environ.get("H2B_SERVER_VERBOSE"):
            super().log_message(format, *args)


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8124)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    os.chdir(repo_root)
    with ReusableTCPServer((args.host, args.port), NoCacheHandler) as httpd:
        print(f"[H2B serve] root={repo_root} url=http://{args.host}:{args.port}/exp_orbit_h2b/web/index.html", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
