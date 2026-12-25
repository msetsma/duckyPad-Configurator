import { test } from '@playwright/test';
import { join } from 'node:path';
import { appDemo } from './demos/app';
import { recordGif } from './gif';

// A short usage GIF of the app (`pnpm shots --gifs`): shots-out/gifs/<theme>/app-today.gif and app-today-sheet.png.
const OUT = join(import.meta.dirname, '..', 'shots-out', 'gifs');

test('gif app-today', async ({ page }, info) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/');
  await page.waitForTimeout(300);
  await recordGif(page, join(OUT, info.project.name, 'app-today.gif'), () => appDemo(page));
});
