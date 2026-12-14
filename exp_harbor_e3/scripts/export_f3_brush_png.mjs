#!/usr/bin/env node
/**
 * Export exact deterministic 512x512 RGBA8 impasto brushstroke texture (seed=1337)
 * directly from read-only upstream `exp_f_ship_npr/src/brush_texture.js` into a lossless PNG.
 *
 * Usage:
 *   node exp_harbor_e3/scripts/export_f3_brush_png.mjs \
 *       --brush-js <PATH_TO_BRUSH_TEXTURE_JS> --out <OUT_PNG>
 */
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { pathToFileURL } from 'node:url';

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i += 2) {
    args[argv[i]] = argv[i + 1];
  }
  return args;
}

function crc32(buf) {
  let crc = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    crc ^= buf[i];
    for (let j = 0; j < 8; j++) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function pngChunk(type, payload) {
  const tbuf = Buffer.from(type, 'ascii');
  const len = Buffer.alloc(4);
  len.writeUInt32BE(payload.length, 0);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([tbuf, payload])), 0);
  return Buffer.concat([len, tbuf, payload, crc]);
}

function writeRgbaPng(outPath, w, h, pixels) {
  const raw = Buffer.alloc(h * (w * 4 + 1));
  for (let y = 0; y < h; y++) {
    const dstOff = y * (w * 4 + 1);
    raw[dstOff] = 0;
    const srcOff = y * w * 4;
    raw.set(pixels.subarray(srcOff, srcOff + w * 4), dstOff + 1);
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 6; // RGBA
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const png = Buffer.concat([
    sig,
    pngChunk('IHDR', ihdr),
    pngChunk('IDAT', zlib.deflateSync(raw, { level: 6 })),
    pngChunk('IEND', Buffer.alloc(0)),
  ]);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, png);
}

async function main() {
  const args = parseArgs(process.argv);
  const brushJs = path.resolve(args['--brush-js']);
  const outPng = path.resolve(args['--out']);
  const seed = Number(args['--seed'] || 1337);
  const size = Number(args['--size'] || 512);

  // Load verbatim upstream module via file URL
  const mod = await import(pathToFileURL(brushJs).href);
  const pixels = mod.generateImpastoBrushData(seed, size);
  writeRgbaPng(outPng, size, size, pixels);
  console.log(`[BRUSH] Exported exact seed=${seed} ${size}x${size} RGBA8 -> ${outPng} (${fs.statSync(outPng).size} B)`);
}

main().catch((err) => { console.error(err); process.exit(1); });
