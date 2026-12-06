// Entry program for a make.fun news-image bounty, by @arafichan.
// Node 22, standard library only. The image is the entry.png next to this
// file, drawn ahead of time by render.py (Pillow, deterministic) from the
// day's verified stories in stories.json: a newspaper front page for Sunday
// 6 December 2026 -- masthead, stat strip, UTC timeline, one giant hero,
// two secondary stories, ten small illustrated panels, an "also on" list,
// region chips, a date-check box and a footer legend.
//
// This program only copies that pre-rendered image to /output/entry.png and
// then checks the copy landed whole: same byte size, same sha256, a real PNG
// signature, and the 1024x1024 dimensions the gate requires. A truncated or
// corrupted copy fails loudly here instead of reaching the judge. The image
// itself is deterministic: render.py draws it from stories.json with no
// randomness, no network and no clock, so two runs of the program write
// identical entry.png files.
//
// Outside the grader's container, MAKEFUN_OUTPUT_DIR stands in for /output
// (the program creates the directory when it does not exist yet):
//   MAKEFUN_OUTPUT_DIR=out node main.ts

import { copyFileSync, mkdirSync, readFileSync, statSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';

const outDir = process.env.MAKEFUN_OUTPUT_DIR ?? '/output';
mkdirSync(outDir, { recursive: true });

const src = new URL('./entry.png', import.meta.url);
const dest = join(outDir, 'entry.png');
copyFileSync(src, dest);

function sha256(path: string): string {
  return createHash('sha256').update(readFileSync(path)).digest('hex');
}

// A copy that lost bytes must fail loudly, not silently.
const srcSize = statSync(src).size;
const destSize = statSync(dest).size;
if (srcSize !== destSize) {
  throw new Error(`entry.png copy incomplete: ${destSize} of ${srcSize} bytes`);
}
// Size alone cannot catch a same-length corruption, so compare digests too.
if (sha256(src) !== sha256(dest)) {
  throw new Error('entry.png copy corrupted: sha256 mismatch after copy');
}

// Confirm the copied file really is the 1024x1024 PNG the gate expects:
// check the PNG signature and the IHDR width/height, so a corrupt or
// swapped file fails here instead of reaching the judge.
const head = readFileSync(dest).subarray(0, 33);
const pngSignature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
if (!head.subarray(0, 8).equals(pngSignature) || head.toString('ascii', 12, 16) !== 'IHDR') {
  throw new Error('entry.png is not a PNG file');
}
const width = head.readUInt32BE(16);
const height = head.readUInt32BE(20);
if (width !== 1024 || height !== 1024) {
  throw new Error(`entry.png is ${width}x${height}, expected 1024x1024`);
}
