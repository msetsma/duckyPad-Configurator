import { test } from '@playwright/test';
import { existsSync, mkdirSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

// Renders every static mockup page in docs/ui-redesign/mockups/ at a wide and a narrow size,
// in the project's colour scheme, to shots-out/mockups/<theme>/<page>[-narrow].png.
const MOCKUPS = join(import.meta.dirname, '..', '..', 'docs', 'ui-redesign', 'mockups');
const OUT = join(import.meta.dirname, '..', 'shots-out', 'mockups');
const SIZES = [{ suffix: '', width: 1280, height: 800 }, { suffix: '-narrow', width: 900, height: 640 }];

const pages = existsSync(MOCKUPS) ? readdirSync(MOCKUPS).filter((f) => f.endsWith('.html')) : [];
const only = process.env.SHOTS_ONLY;

for (const file of pages) {
  if (only && !file.includes(only)) continue;
  test(`mockup ${file}`, async ({ page }, info) => {
    const dir = join(OUT, info.project.name);
    mkdirSync(dir, { recursive: true });
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await page.goto(pathToFileURL(join(MOCKUPS, file)).href);
      await page.waitForTimeout(200);
      await page.screenshot({ path: join(dir, `${file.replace(/\.html$/, '')}${size.suffix}.png`) });
    }
  });
}
