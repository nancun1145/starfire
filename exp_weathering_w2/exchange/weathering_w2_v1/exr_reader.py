#!/usr/bin/env python3
"""Minimal pure-Python ZIP-compressed float32 OpenEXR scanline reader (zero external deps)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
import numpy as np


def read_exr_zip_float32(path: Path) -> dict[str, np.ndarray]:
    """Read a ZIP (compression=3) float32 OpenEXR scanline image into {channel_name: HxW float32}."""
    raw = path.read_bytes()
    magic, _ver = struct.unpack_from("<II", raw, 0)
    if magic != 20000630:
        raise ValueError(f"Not an OpenEXR file: {path}")
    pos = 8
    channels: list[tuple[str, int]] = []
    dw = None
    comp = None
    while raw[pos] != 0:
        end = raw.index(0, pos)
        name = raw[pos:end].decode("ascii")
        pos = end + 1
        end = raw.index(0, pos)
        pos = end + 1  # skip attr type string
        (size,) = struct.unpack_from("<I", raw, pos)
        pos += 4
        val = raw[pos : pos + size]
        pos += size
        if name == "dataWindow":
            dw = struct.unpack("<iiii", val)
        elif name == "compression":
            comp = val[0]
        elif name == "channels":
            cp = 0
            while val[cp] != 0:
                ce = val.index(0, cp)
                cname = val[cp:ce].decode("ascii")
                cp = ce + 1
                (ptype,) = struct.unpack_from("<i", val, cp)
                cp += 16
                channels.append((cname, ptype))
    pos += 1  # end of header
    assert dw is not None and comp == 3, f"Unsupported EXR layout comp={comp} dw={dw}"
    x0, y0, x1, y1 = dw
    W, H = x1 - x0 + 1, y1 - y0 + 1
    n_blocks = (H + 15) // 16
    offsets = struct.unpack_from(f"<{n_blocks}Q", raw, pos)
    out = {cname: np.zeros((H, W), dtype=np.float32) for cname, _ in channels}
    for off in offsets:
        y_blk, packed_sz = struct.unpack_from("<ii", raw, off)
        data = zlib.decompress(raw[off + 8 : off + 8 + packed_sz])
        n = len(data)
        half = (n + 1) // 2
        deltas = np.frombuffer(data, dtype=np.uint8).astype(np.int32)
        deltas[1:] -= 128
        recon = (np.cumsum(deltas) & 0xFF).astype(np.uint8)
        deint = np.empty(n, dtype=np.uint8)
        deint[0::2] = recon[:half]
        deint[1::2] = recon[half:]
        lines = min(16, H - (y_blk - y0))
        arr = np.frombuffer(deint.tobytes(), dtype="<f4").reshape(lines, len(channels), W)
        for ci, (cname, _) in enumerate(channels):
            out[cname][y_blk - y0 : y_blk - y0 + lines, :] = arr[:, ci, :]
    return out
