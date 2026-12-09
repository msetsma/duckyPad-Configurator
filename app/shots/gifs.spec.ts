import { test } from '@playwright/test';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DEMOS } from './demos';
import { recordGif } from './gif';

// Short usage GIFs (`pnpm shots --gifs`): shots-out/gifs/<theme>/<demo>.gif and <demo>-sheet.png.
const MOCKUPS = join(import.meta.dirname, '..', '..', 'docs', 'ui-redesign', 'mockups');
const OUT = join(import.meta.dirname, '..', 'shots-out', 'gifs');
const only = process.env.SHOTS_ONLY;

for (const [name, demo] of Object.entries(DEMOS)) {
  if (only && !name.includes(only)) continue;
  test(`gif ${name}`, async ({ page }, info) => {
    test.setTimeout(90_000);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(demo.target === 'app' ? '/' : pathToFileURL(join(MOCKUPS, demo.target.mockup)).href);
    await page.waitForTimeout(300);
    await recordGif(page, join(OUT, info.project.name, `${name}.gif`), () => demo.run(page));
  });
}
