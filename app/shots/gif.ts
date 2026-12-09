import type { Browser, Page } from '@playwright/test';
import gifenc from 'gifenc';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { PNG } from 'pngjs';

const { GIFEncoder, applyPalette, quantize } = gifenc; // CommonJS package: named imports fail in Node

// Records a page while `run` drives it: a screenshot every `interval` ms, encoded as an animated
// GIF, plus a contact sheet of a few evenly spaced frames (<name>-sheet.png) so an agent can review
// the motion without a GIF viewer.

interface Frame {
  png: Buffer;
  at: number;
}

export interface GifOptions {
  /** Time between captured frames, in ms. */
  interval?: number;
  /** Frames on the contact sheet. */
  sheetFrames?: number;
}

export async function recordGif(page: Page, out: string, run: () => Promise<void>, options: GifOptions = {}) {
  const interval = options.interval ?? 120;
  const frames: Frame[] = [];
  let recording = true;
  const loop = (async () => {
    while (recording) {
      const started = Date.now();
      frames.push({ png: await page.screenshot({ scale: 'css' }), at: started });
      await new Promise((r) => setTimeout(r, Math.max(0, interval - (Date.now() - started))));
    }
  })();
  try {
    await run();
    await page.waitForTimeout(900);
  } finally {
    recording = false;
    await loop;
  }
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, encode(frames));
  await writeSheet(page.context().browser(), out.replace(/\.gif$/, '-sheet.png'), frames, options.sheetFrames ?? 6);
}

const GIF_WIDTH = 960;
const TRANSPARENT = 255;

interface Image {
  width: number;
  height: number;
  data: Uint8Array;
}

/** Box-filter downscale to `width` px (no-op when the image is already that narrow). */
function shrink(png: Buffer, width: number): Image {
  const src = PNG.sync.read(png);
  if (src.width <= width) return { width: src.width, height: src.height, data: src.data };
  const scale = src.width / width;
  const height = Math.round(src.height / scale);
  const data = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) {
    const y0 = Math.floor(y * scale), y1 = Math.max(y0 + 1, Math.floor((y + 1) * scale));
    for (let x = 0; x < width; x++) {
      const x0 = Math.floor(x * scale), x1 = Math.max(x0 + 1, Math.floor((x + 1) * scale));
      const sum = [0, 0, 0];
      for (let sy = y0; sy < y1; sy++) {
        for (let sx = x0; sx < x1; sx++) {
          const i = (sy * src.width + sx) * 4;
          sum[0] += src.data[i]; sum[1] += src.data[i + 1]; sum[2] += src.data[i + 2];
        }
      }
      const n = (y1 - y0) * (x1 - x0), o = (y * width + x) * 4;
      data[o] = sum[0] / n; data[o + 1] = sum[1] / n; data[o + 2] = sum[2] / n; data[o + 3] = 255;
    }
  }
  return { width, height, data };
}

// gifenc quantizes in RGB565, so a flat white repainted in a later frame comes out 248,252,248
// next to untouched 255 white and leaves ghost outlines. Moving each palette entry to the mean of
// the real pixels mapped to it restores exact colours for flat areas.
function refine(palette: number[][], index: Uint8Array, data: Uint8Array, skip = -1) {
  const sums = palette.map(() => [0, 0, 0, 0]);
  for (let q = 0; q < index.length; q++) {
    const k = index[q];
    if (k === skip) continue;
    const s = sums[k];
    s[0] += data[q * 4]; s[1] += data[q * 4 + 1]; s[2] += data[q * 4 + 2]; s[3]++;
  }
  sums.forEach((s, k) => { if (s[3]) palette[k] = [Math.round(s[0] / s[3]), Math.round(s[1] / s[3]), Math.round(s[2] / s[3])]; });
}

const same = (a: Uint8Array, b: Uint8Array) => a.length === b.length && Buffer.compare(a, b) === 0;

// Identical frames merge into one longer frame; after the first frame only changed pixels are
// drawn (the rest is transparent over the previous frame), which keeps a mostly still UI small.
function encode(frames: readonly Frame[]): Uint8Array {
  const images = frames.map((f) => shrink(f.png, GIF_WIDTH));
  const runs: { image: Image; delay: number }[] = [];
  images.forEach((image, i) => {
    const delay = frames[i + 1] ? frames[i + 1].at - frames[i].at : 1500;
    const last = runs.at(-1);
    if (last && same(last.image.data, image.data)) last.delay += delay;
    else runs.push({ image, delay });
  });
  const gif = GIFEncoder();
  runs.forEach(({ image, delay }, i) => {
    const prev = runs[i - 1]?.image.data;
    if (!prev) {
      const palette = quantize(image.data, 256);
      const index = applyPalette(image.data, palette);
      refine(palette, index, image.data);
      gif.writeFrame(index, image.width, image.height, { palette, delay });
      return;
    }
    const changed = new Uint8Array(image.data.length);
    let count = 0;
    for (let p = 0; p < image.data.length; p += 4) {
      if (image.data[p] !== prev[p] || image.data[p + 1] !== prev[p + 1] || image.data[p + 2] !== prev[p + 2]) {
        changed.set(image.data.subarray(p, p + 4), count * 4);
        count++;
      }
    }
    const palette = quantize(changed.subarray(0, Math.max(4, count * 4)), 255);
    while (palette.length < 256) palette.push([0, 0, 0]);
    const index = applyPalette(image.data, palette.slice(0, 255));
    for (let p = 0, q = 0; p < image.data.length; p += 4, q++) {
      if (image.data[p] === prev[p] && image.data[p + 1] === prev[p + 1] && image.data[p + 2] === prev[p + 2]) index[q] = TRANSPARENT;
    }
    refine(palette, index, image.data, TRANSPARENT);
    gif.writeFrame(index, image.width, image.height, { palette, delay, transparent: true, transparentIndex: TRANSPARENT, dispose: 1 });
  });
  gif.finish();
  return gif.bytes();
}

async function writeSheet(browser: Browser | null, out: string, frames: readonly Frame[], count: number) {
  if (!browser || frames.length === 0) return;
  const picks = Array.from({ length: Math.min(count, frames.length) }, (_, i) =>
    frames[Math.round((i * (frames.length - 1)) / Math.max(1, count - 1))]);
  const cells = picks
    .map((f, i) => `<figure><img src="data:image/png;base64,${f.png.toString('base64')}"><figcaption>${i + 1}</figcaption></figure>`)
    .join('');
  const page = await browser.newPage({ viewport: { width: 1920, height: 400 } });
  await page.setContent(`<style>body{margin:0;background:#222;display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:8px}
    figure{margin:0;position:relative}img{width:100%;display:block}
    figcaption{position:absolute;top:4px;left:4px;background:#000c;color:#fff;font:bold 14px sans-serif;padding:2px 6px}</style>${cells}`);
  await page.screenshot({ path: out, fullPage: true });
  await page.close();
}
