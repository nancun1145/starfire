#!/usr/bin/env python3
"""
Starfire Sprite Atlas Packer (Wave 1A)
Packs all sprites registered in js/assets_manifest.js (assets/sprites/*.webp)
into power-of-two <= 2048x2048 lossless WebP texture atlases with:
  - Alpha trimming (origW, origH, trimX, trimY, w, h)
  - 2px transparent gutter padding on all sides (zero GPU bleed)
  - Zeroed RGB on all transparent pixels (alpha == 0 -> RGBA 0,0,0,0)
  - Lossless exact=True WebP output
  - MaxRects Best-Short-Side-Fit (BSSF) packing with automatic multi-sheet spillover
  - Automated pixel-exact round-trip & gutter verification
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parent.parent
MANIFEST_JS = ROOT / "js" / "assets_manifest.js"
ATLAS_DIR = ROOT / "assets" / "atlases"
OUT_MANIFEST = ATLAS_DIR / "atlas_manifest.json"

PADDING = 2
MAX_SHEET_SIZE = 2048
CANDIDATE_DIMS: List[Tuple[int, int]] = [
    (256, 256),
    (512, 256),
    (512, 512),
    (1024, 512),
    (512, 1024),
    (1024, 1024),
    (2048, 1024),
    (1024, 2048),
    (2048, 2048),
]


@dataclass
class SpriteItem:
    key: str
    src_path: Path
    rgba: np.ndarray  # trimmed (h, w, 4), uint8, zeroed RGB where alpha==0
    w: int
    h: int
    trim_x: int
    trim_y: int
    orig_w: int
    orig_h: int


@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


class MaxRectsBin:
    """MaxRects rectangle bin packer (Best Short Side Fit)."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.free_rects: List[Rect] = [Rect(0, 0, width, height)]
        self.used_rects: List[Rect] = []

    def insert(self, w: int, h: int) -> Optional[Rect]:
        best_node: Optional[Rect] = None
        best_short = 1 << 30
        best_long = 1 << 30

        for fr in self.free_rects:
            if fr.w >= w and fr.h >= h:
                leftover_h = abs(fr.w - w)
                leftover_v = abs(fr.h - h)
                short_side = min(leftover_h, leftover_v)
                long_side = max(leftover_h, leftover_v)
                if short_side < best_short or (
                    short_side == best_short and long_side < best_long
                ):
                    best_node = Rect(fr.x, fr.y, w, h)
                    best_short = short_side
                    best_long = long_side

        if best_node is None:
            return None

        self._place_rect(best_node)
        return best_node

    def _place_rect(self, node: Rect) -> None:
        new_free: List[Rect] = []
        for fr in self.free_rects:
            if not self._intersects(fr, node):
                new_free.append(fr)
                continue
            # Split fr around node
            if node.x > fr.x and node.x < fr.x + fr.w:
                new_free.append(Rect(fr.x, fr.y, node.x - fr.x, fr.h))
            if node.x + node.w < fr.x + fr.w:
                new_free.append(
                    Rect(node.x + node.w, fr.y, (fr.x + fr.w) - (node.x + node.w), fr.h)
                )
            if node.y > fr.y and node.y < fr.y + fr.h:
                new_free.append(Rect(fr.x, fr.y, fr.w, node.y - fr.y))
            if node.y + node.h < fr.y + fr.h:
                new_free.append(
                    Rect(fr.x, node.y + node.h, fr.w, (fr.y + fr.h) - (node.y + node.h))
                )

        self.free_rects = self._prune_free_list(new_free)
        self.used_rects.append(node)

    @staticmethod
    def _intersects(a: Rect, b: Rect) -> bool:
        return not (
            a.x >= b.x + b.w
            or a.x + a.w <= b.x
            or a.y >= b.y + b.h
            or a.y + a.h <= b.y
        )

    @staticmethod
    def _is_contained(a: Rect, b: Rect) -> bool:
        return (
            a.x >= b.x
            and a.y >= b.y
            and a.x + a.w <= b.x + b.w
            and a.y + a.h <= b.y + b.h
        )

    def _prune_free_list(self, rects: List[Rect]) -> List[Rect]:
        # Remove zero-area or fully contained rects
        rects = [r for r in rects if r.w > 0 and r.h > 0]
        pruned: List[Rect] = []
        n = len(rects)
        for i in range(n):
            ri = rects[i]
            contained = False
            for j in range(n):
                if i == j:
                    continue
                rj = rects[j]
                if self._is_contained(ri, rj):
                    # Break exact-duplicate ties deterministically
                    if (
                        ri.x == rj.x
                        and ri.y == rj.y
                        and ri.w == rj.w
                        and ri.h == rj.h
                        and i < j
                    ):
                        continue
                    contained = True
                    break
            if not contained:
                pruned.append(ri)
        return pruned


def parse_sprite_manifest(manifest_js_path: Path) -> List[Tuple[str, Path]]:
    text = manifest_js_path.read_text(encoding="utf-8")
    entries = re.findall(r'"([^"]+)"\s*:\s*"([^"]+)"', text)
    sprites: List[Tuple[str, Path]] = []
    seen = set()
    for key, rel_path in entries:
        norm = rel_path.lstrip("./")
        if norm.startswith("assets/sprites/") and norm.endswith(".webp"):
            if key in seen:
                raise ValueError(f"Duplicate sprite key in manifest: {key}")
            seen.add(key)
            full_path = ROOT / norm
            if not full_path.is_file():
                raise FileNotFoundError(f"Missing sprite file for key '{key}': {full_path}")
            sprites.append((key, full_path))
    return sprites


def load_and_trim_sprite(key: str, src_path: Path) -> SpriteItem:
    im = Image.open(src_path).convert("RGBA")
    orig_w, orig_h = im.size
    arr = np.array(im, dtype=np.uint8)
    # Zero RGB on all fully transparent pixels
    transparent = arr[:, :, 3] == 0
    arr[transparent, :3] = 0

    ys, xs = np.where(arr[:, :, 3] > 0)
    if len(xs) == 0:
        # Degenerate fully transparent sprite fallback
        trimmed = np.zeros((1, 1, 4), dtype=np.uint8)
        return SpriteItem(key, src_path, trimmed, 1, 1, 0, 0, orig_w, orig_h)

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    trimmed = np.ascontiguousarray(arr[y0:y1, x0:x1, :])
    return SpriteItem(
        key=key,
        src_path=src_path,
        rgba=trimmed,
        w=x1 - x0,
        h=y1 - y0,
        trim_x=x0,
        trim_y=y0,
        orig_w=orig_w,
        orig_h=orig_h,
    )


def try_pack_single_sheet(
    items: List[SpriteItem], width: int, height: int, padding: int
) -> Optional[List[Tuple[SpriteItem, int, int]]]:
    """Try packing all items into (width, height) with `padding` gutter around every sprite."""
    # Reserve an outer border of `padding` and add `padding` on the right/bottom of each sprite,
    # guaranteeing >= padding from every sheet edge and >= padding between any two sprites.
    # For extra safety against subpixel bleed, we allocate (w + 2*padding, h + 2*padding)
    # per sprite when space permits — giving >= 2px to sheet border and >= 4px between neighbors!
    packer = MaxRectsBin(width, height)
    placed: List[Tuple[SpriteItem, int, int]] = []
    for item in items:
        slot = packer.insert(item.w + 2 * padding, item.h + 2 * padding)
        if slot is None:
            return None
        placed.append((item, slot.x + padding, slot.y + padding))
    return placed


def pack_into_sheets(
    items: List[SpriteItem], padding: int = PADDING
) -> List[Tuple[int, int, List[Tuple[SpriteItem, int, int]]]]:
    """
    Pack sprites into one or more power-of-two sheets <= 2048x2048.
    Sorted by max(h, w) descending, then area descending, then key for deterministic layout.
    """
    remaining = sorted(
        items, key=lambda s: (-max(s.w, s.h), -(s.w * s.h), s.key)
    )
    sheets: List[Tuple[int, int, List[Tuple[SpriteItem, int, int]]]] = []

    while remaining:
        # First check if all remaining items fit on a single candidate power-of-two sheet
        fitted = None
        for cw, ch in CANDIDATE_DIMS:
            if cw > MAX_SHEET_SIZE or ch > MAX_SHEET_SIZE:
                continue
            res = try_pack_single_sheet(remaining, cw, ch, padding)
            if res is not None:
                fitted = (cw, ch, res)
                break

        if fitted is not None:
            sheets.append(fitted)
            break

        # Otherwise fill a MAX_SHEET_SIZE x MAX_SHEET_SIZE sheet greedily and spill over
        packer = MaxRectsBin(MAX_SHEET_SIZE, MAX_SHEET_SIZE)
        placed: List[Tuple[SpriteItem, int, int]] = []
        next_remaining: List[SpriteItem] = []
        for item in remaining:
            slot = packer.insert(item.w + 2 * padding, item.h + 2 * padding)
            if slot is not None:
                placed.append((item, slot.x + padding, slot.y + padding))
            else:
                next_remaining.append(item)

        if not placed:
            raise RuntimeError(
                f"Sprite '{remaining[0].key}' ({remaining[0].w}x{remaining[0].h}) "
                f"exceeds max sheet size {MAX_SHEET_SIZE}x{MAX_SHEET_SIZE}"
            )

        sheets.append((MAX_SHEET_SIZE, MAX_SHEET_SIZE, placed))
        remaining = next_remaining

    return sheets


def build_and_verify() -> Dict:
    ATLAS_DIR.mkdir(parents=True, exist_ok=True)
    sprite_entries = parse_sprite_manifest(MANIFEST_JS)
    items = [load_and_trim_sprite(k, p) for k, p in sprite_entries]
    items_by_key = {it.key: it for it in items}

    packed_sheets = pack_into_sheets(items, padding=PADDING)

    # Clean up stale sprites_*.webp sheets if count shrunk
    for old in ATLAS_DIR.glob("sprites_*.webp"):
        old.unlink()

    sheets_meta = []
    frames: Dict[str, Dict] = {}

    for idx, (sw, sh, placements) in enumerate(packed_sheets):
        sheet_id = f"sprites_{idx}"
        sheet_file = f"{sheet_id}.webp"
        sheet_path = ATLAS_DIR / sheet_file

        canvas = np.zeros((sh, sw, 4), dtype=np.uint8)
        for item, px, py in placements:
            canvas[py : py + item.h, px : px + item.w, :] = item.rgba
            frames[item.key] = {
                "sheet": sheet_file,
                "x": px,
                "y": py,
                "w": item.w,
                "h": item.h,
                "trimX": item.trim_x,
                "trimY": item.trim_y,
                "origW": item.orig_w,
                "origH": item.orig_h,
            }

        # Double-check zeroed RGB for all transparent pixels on full canvas
        canvas[canvas[:, :, 3] == 0, :3] = 0

        sheet_img = Image.fromarray(canvas, "RGBA")
        sheet_img.save(
            sheet_path,
            format="WEBP",
            lossless=True,
            exact=True,
            quality=100,
            method=6,
        )

        # Strict round-trip verification
        reloaded = np.array(Image.open(sheet_path).convert("RGBA"), dtype=np.uint8)
        if reloaded.shape != (sh, sw, 4):
            raise AssertionError(f"Reloaded shape mismatch for {sheet_file}")
        if not np.array_equal(reloaded, canvas):
            raise AssertionError(f"Lossless exact=True round-trip mismatch in {sheet_file}")
        trans_rgb_max = int(reloaded[reloaded[:, :, 3] == 0, :3].max()) if np.any(reloaded[:, :, 3] == 0) else 0
        if trans_rgb_max != 0:
            raise AssertionError(f"Non-zero RGB found in transparent pixels of {sheet_file}")

        # Verify 2px transparent gutter around EVERY sprite and exact pixel identity
        for item, px, py in placements:
            region = reloaded[py : py + item.h, px : px + item.w, :]
            if not np.array_equal(region, item.rgba):
                raise AssertionError(f"Sprite pixel mismatch after packing: {item.key}")
            # Check 2px ring around sprite is strictly zeroed transparent
            assert px >= PADDING and py >= PADDING
            assert px + item.w + PADDING <= sw and py + item.h + PADDING <= sh
            ring = reloaded[py - PADDING : py + item.h + PADDING, px - PADDING : px + item.w + PADDING, :].copy()
            ring[PADDING : PADDING + item.h, PADDING : PADDING + item.w, :] = 0
            if int(ring.max()) != 0:
                raise AssertionError(f"Gutter violation detected around sprite: {item.key}")

        used_area = sum(it.w * it.h for it, _, _ in placements)
        padded_area = sum((it.w + 2 * PADDING) * (it.h + 2 * PADDING) for it, _, _ in placements)
        sheets_meta.append(
            {
                "id": sheet_id,
                "file": sheet_file,
                "path": f"./assets/atlases/{sheet_file}",
                "width": sw,
                "height": sh,
                "count": len(placements),
                "bytes": sheet_path.stat().st_size,
                "fillRatio": round(used_area / (sw * sh), 4),
                "paddedFillRatio": round(padded_area / (sw * sh), 4),
            }
        )

    # Sort frames alphabetically for deterministic diff-friendly JSON
    sorted_frames = {k: frames[k] for k in sorted(frames.keys())}
    assert len(sorted_frames) == len(items_by_key)

    manifest_obj = {
        "version": 1,
        "padding": PADDING,
        "totalSprites": len(sorted_frames),
        "sheets": sheets_meta,
        "frames": sorted_frames,
    }
    OUT_MANIFEST.write_text(
        json.dumps(manifest_obj, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return manifest_obj


def main() -> int:
    res = build_and_verify()
    print(f"Packed {res['totalSprites']} sprites into {len(res['sheets'])} atlas sheet(s):")
    for s in res["sheets"]:
        print(
            f"  - {s['file']}: {s['width']}x{s['height']}, {s['count']} sprites, "
            f"{s['bytes']:,} bytes (fill={s['fillRatio']*100:.1f}%, padded={s['paddedFillRatio']*100:.1f}%)"
        )
    print(f"Manifest written: {OUT_MANIFEST} ({OUT_MANIFEST.stat().st_size:,} bytes)")
    print("Verification PASSED: 100% pixel-exact round-trip, zeroed transparent RGB, 2px transparent gutter.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
