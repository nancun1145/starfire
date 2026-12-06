#!/usr/bin/env python3
"""星火 pixelization pipeline CLI (HD master -> 416x234 pixel map / 48x48 sprite).

Run from anywhere (paths are taken as given / relative to the cwd):

  # scene map: 16:9 RGB master -> 416x234 lossless webp (recipe of the shipped maps)
  python3 tools/pixelize.py map  assets/hd_masters/map_x.png assets/maps/map_x.webp [--colors 38] [--dither 5.2]

  # sprite: RGBA (or flat-background RGB) master -> 48x48 transparent webp with 1px Sel-Out outline
  python3 tools/pixelize.py sprite assets/hd_masters/foo.webp assets/sprites/foo.webp [--size 48] [--colors 22]

  # previews: N x nearest-neighbour upscale, optional side-by-side with other images
  python3 tools/pixelize.py preview assets/maps/map_x.webp out.png [--scale 4] [--compare assets/maps/map_ep4_cambrian.webp]

Pipeline (map): center-crop to 16:9 -> bilateral -> 4x cubic -> PixelOE outline expansion (thickness 1)
-> contrast block downscale -> 4x4 Bayer on low-edge L -> sat x1.12 -> weighted LAB k-means
-> despeckle -> Aseprite L-corner thinning.  See tools/README.md.
"""
import argparse
import os
import sys

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aseprite_grade import studio_aseprite_map  # noqa: E402
from build_aseprite_v4_assets import clean_and_pixelize_sprite  # noqa: E402


# ----------------------------------------------------------------------------- helpers
def crop_to_aspect(img, w, h):
    """Center-crop a PIL image to the w:h aspect ratio (no resampling)."""
    iw, ih = img.size
    target = w / h
    if abs(iw / ih - target) < 1e-3:
        return img
    if iw / ih > target:  # too wide
        nw = int(round(ih * target))
        x0 = (iw - nw) // 2
        return img.crop((x0, 0, x0 + nw, ih))
    nh = int(round(iw / target))
    y0 = (ih - nh) // 2
    return img.crop((0, y0, iw, y0 + nh))


def key_out_background(img, tol=28):
    """Give an RGB master with a flat background an alpha channel by flood-filling from the border.

    Only used when the sprite master has no real transparency (e.g. an AI image on a plain backdrop).
    """
    rgb = np.array(img.convert('RGB'))
    h, w, _ = rgb.shape
    mask = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
    work = rgb.copy()
    seeds = [(x, 0) for x in range(0, w, 8)] + [(x, h - 1) for x in range(0, w, 8)] + \
            [(0, y) for y in range(0, h, 8)] + [(w - 1, y) for y in range(0, h, 8)]
    for sx, sy in seeds:
        if mask[sy + 1, sx + 1]:
            continue
        cv2.floodFill(work, mask, (sx, sy), 0, (tol,) * 3, (tol,) * 3, flags)
    bg = mask[1:-1, 1:-1] > 0
    # soften by one pixel so anti-aliased fringe goes away
    bg = cv2.dilate(bg.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, alpha]), 'RGBA')


def save_webp(img, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    img.save(path, 'WEBP', lossless=True, quality=100, method=6)


def upscale(img, s):
    return img.resize((img.width * s, img.height * s), Image.Resampling.NEAREST)


# ----------------------------------------------------------------------------- commands
def cmd_map(a):
    src = Image.open(a.src).convert('RGB')
    src = crop_to_aspect(src, a.width, a.height)
    rgb = np.array(src)
    res = studio_aseprite_map(rgb, a.width, a.height, n_colors=a.colors, water_dither_amp=a.dither,
                              sat_boost=a.sat)
    out = Image.fromarray(res)
    save_webp(out, a.out)
    ncol = len(out.getcolors(1 << 16) or [])
    print(f'map  {a.src} -> {a.out}  {out.size[0]}x{out.size[1]}  {ncol} colours  {os.path.getsize(a.out)} B')
    if a.preview:
        upscale(out, a.preview_scale).save(a.preview)
        print(f'preview -> {a.preview}')


def cmd_sprite(a):
    src_path = a.src
    im = Image.open(src_path)
    has_alpha = im.mode in ('RGBA', 'LA', 'P') and np.array(im.convert('RGBA'))[:, :, 3].min() < 250
    tmp = None
    if not has_alpha or a.key_bg:
        keyed = key_out_background(im, tol=a.key_tol)
        tmp = a.out + '.keyed.png'
        keyed.save(tmp)
        src_path = tmp
        print(f'note: master had no transparency; keyed flat background (tol={a.key_tol})')
    w = a.size if a.width is None else a.width
    h = a.size if a.height is None else a.height
    # 'jellyfish' is the special name that skips enclosed-white-pocket removal
    name = 'jellyfish' if a.keep_white else os.path.splitext(os.path.basename(a.out))[0]
    sp = clean_and_pixelize_sprite(name, src_path, (w, h), n_colors=a.colors)
    save_webp(sp, a.out)
    if tmp and not a.keep_tmp:
        os.remove(tmp)
    print(f'sprite {a.src} -> {a.out}  {w}x{h}  {os.path.getsize(a.out)} B')
    if a.preview:
        bg = Image.new('RGBA', sp.size, (38, 168, 178, 255))
        bg.alpha_composite(sp)
        upscale(bg.convert('RGB'), a.preview_scale).save(a.preview)
        print(f'preview -> {a.preview}')


def cmd_preview(a):
    imgs = [Image.open(a.src).convert('RGBA')] + [Image.open(p).convert('RGBA') for p in (a.compare or [])]
    ups = [upscale(i, a.scale) for i in imgs]
    gap = 8
    W = sum(u.width for u in ups) + gap * (len(ups) - 1)
    H = max(u.height for u in ups)
    sheet = Image.new('RGBA', (W, H), (20, 24, 30, 255))
    x = 0
    for u in ups:
        sheet.alpha_composite(u, (x, 0))
        x += u.width + gap
    sheet.convert('RGB').save(a.out)
    print(f'preview -> {a.out}  {W}x{H}')


ROLE_COLORS = {'energy': (255, 200, 40), 'mineral': (120, 200, 255), 'gene': (230, 90, 255), 'food': (90, 240, 110)}


def cmd_overlay(a):
    """Draw <key>.layout.json (hero, landmarks, swimZone) over the map for coordinate QA."""
    import json
    from PIL import ImageDraw
    lay = json.load(open(a.layout, encoding='utf-8'))
    s = a.scale
    img = upscale(Image.open(a.map).convert('RGB'), s)
    d = ImageDraw.Draw(img)
    if 'swimZone' in lay:
        x0, y0, x1, y1 = lay['swimZone']
        d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], outline=(255, 255, 255), width=2)
    for lm in lay.get('landmarks', []):
        c = ROLE_COLORS.get(lm.get('role'), (255, 255, 255))
        x, y, r = lm['x'] * s, lm['y'] * s, lm.get('r', 10) * s
        d.ellipse([x - r, y - r, x + r, y + r], outline=c, width=3)
        d.text((x - r + 4, y - r + 4), f"{lm['id']} ({lm.get('role')})", fill=c)
    if 'hero' in lay:
        hx, hy = lay['hero'][0] * s, lay['hero'][1] * s
        d.line([hx - 14, hy, hx + 14, hy], fill=(255, 60, 60), width=3)
        d.line([hx, hy - 14, hx, hy + 14], fill=(255, 60, 60), width=3)
    img.save(a.out)
    print(f'overlay -> {a.out}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    m = sub.add_parser('map', help='HD 16:9 master -> 416x234 pixel map')
    m.add_argument('src')
    m.add_argument('out')
    m.add_argument('--colors', type=int, default=38, help='palette size (shipped maps: 34-42)')
    m.add_argument('--dither', type=float, default=5.2, help='4x4 Bayer amplitude on LAB L (shipped: 5.2)')
    m.add_argument('--sat', type=float, default=1.12, help='HSV saturation multiplier before quantization (shipped: 1.12)')
    m.add_argument('--width', type=int, default=416)
    m.add_argument('--height', type=int, default=234)
    m.add_argument('--preview', help='also write an upscaled PNG here')
    m.add_argument('--preview-scale', type=int, default=4)
    m.set_defaults(func=cmd_map)

    s = sub.add_parser('sprite', help='RGBA master -> small transparent sprite with 1px Sel-Out outline')
    s.add_argument('src')
    s.add_argument('out')
    s.add_argument('--size', type=int, default=48, help='square canvas size (species: 48)')
    s.add_argument('--width', type=int, help='override canvas width')
    s.add_argument('--height', type=int, help='override canvas height')
    s.add_argument('--colors', type=int, default=22)
    s.add_argument('--keep-white', action='store_true', help='do not delete enclosed near-white pockets')
    s.add_argument('--key-bg', action='store_true', help='force flat-background keying even if alpha exists')
    s.add_argument('--key-tol', type=int, default=28)
    s.add_argument('--keep-tmp', action='store_true')
    s.add_argument('--preview', help='also write an upscaled PNG (on the game teal) here')
    s.add_argument('--preview-scale', type=int, default=6)
    s.set_defaults(func=cmd_sprite)

    p = sub.add_parser('preview', help='nearest-neighbour upscale, optionally side by side with others')
    p.add_argument('src')
    p.add_argument('out')
    p.add_argument('--scale', type=int, default=4)
    p.add_argument('--compare', nargs='*', help='extra images placed to the right')
    p.set_defaults(func=cmd_preview)

    o = sub.add_parser('overlay', help='draw <key>.layout.json hot-spots over a map (QA)')
    o.add_argument('map')
    o.add_argument('layout')
    o.add_argument('out')
    o.add_argument('--scale', type=int, default=4)
    o.set_defaults(func=cmd_overlay)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == '__main__':
    main()
