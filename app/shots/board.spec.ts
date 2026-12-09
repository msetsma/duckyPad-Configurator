import { test } from '@playwright/test';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

// One image per size comparing every mockup in light and dark (`pnpm shots --board`, after
// `--mockups`): shots-out/mockups/board.png and board-narrow.png. Rows are mockups, columns themes.
const DIR = join(import.meta.dirname, '..', 'shots-out', 'mockups');
const THEMES = ['light', 'dark'];

test('mockup board', async ({ page }, info) => {
  test.skip(info.project.name !== 'light', 'one board for both themes');
  for (const suffix of ['', '-narrow']) {
    const names = existsSync(join(DIR, 'light'))
      ? readdirSync(join(DIR, 'light')).filter((f) => f.endsWith(`${suffix}.png`) && (suffix || !f.endsWith('-narrow.png')))
      : [];
    const rows = names.map((file) => {
      const cells = THEMES.map((theme) => {
        const path = join(DIR, theme, file);
        if (!existsSync(path)) return '<div></div>';
        return `<figure><img src="data:image/png;base64,${readFileSync(path).toString('base64')}"><figcaption>${file.replace('.png', '')} · ${theme}</figcaption></figure>`;
      });
      return cells.join('');
    });
    await page.setViewportSize({ width: 2400, height: 600 });
    await page.setContent(`<style>body{margin:0;background:#1b1b1f;display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px}
      figure{margin:0}img{width:100%;display:block;border-radius:6px}
      figcaption{color:#eee;font:600 18px system-ui;padding:6px 2px}</style>${rows.join('')}`);
    await page.screenshot({ path: join(DIR, `board${suffix}.png`), fullPage: true, scale: 'css' });
  }
});
