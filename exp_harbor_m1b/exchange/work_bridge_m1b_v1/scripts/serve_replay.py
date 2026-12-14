#!/usr/bin/env python3
"""
exp_harbor_m1b / scripts / serve_replay.py
Zero-dependency Python HTTP/1.1 static server with full RFC 7233 Byte-Range (HTTP 206) support
for smooth local offline HTML5 MP4 scrubbing, Before/After plate switching, E6 B spot-check,
and dual-camera round-trip replay verification.
Usage:
  /usr/bin/python3 exp_harbor_m1b/scripts/serve_replay.py --root /home/antigravity/starfire_harbor_m1b --port 8793
Open: http://127.0.0.1:8793/exp_harbor_m1b/replay/index.html
"""
import argparse
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


class RangeHTTPRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()
        if not os.path.exists(path):
            self.send_error(404, "File not found")
            return None
        ctype = self.guess_type(path)
        fsize = os.path.getsize(path)
        rng = self.headers.get("Range")
        if rng:
            m = RANGE_RE.match(rng.strip())
            if m:
                start_s, end_s = m.group(1), m.group(2)
                if start_s == "" and end_s != "":
                    length = int(end_s)
                    start = max(0, fsize - length)
                    end = fsize - 1
                else:
                    start = int(start_s) if start_s else 0
                    end = int(end_s) if end_s else fsize - 1
                end = min(end, fsize - 1)
                if start > end or start >= fsize:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{fsize}")
                    self.end_headers()
                    return None
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Range", f"bytes {start}-{end}/{fsize}")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                f = open(path, "rb")
                f.seek(start)
                self._range_remaining = end - start + 1
                return f
        self._range_remaining = None
        return super().send_head()

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_range_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        bufsize = 65536
        while rem > 0:
            chunk = source.read(min(bufsize, rem))
            if not chunk:
                break
            outputfile.write(chunk)
            rem -= len(chunk)

    def log_message(self, format, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8793)
    args = ap.parse_args()
    root = str(args.root.resolve())

    class Handler(RangeHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving {root} at http://{args.host}:{args.port}/exp_harbor_m1b/replay/index.html", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
