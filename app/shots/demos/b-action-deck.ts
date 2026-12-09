import { expect, type Locator, type Page } from '@playwright/test';
import type { Demo } from './types';

const pause = (page: Page, ms = 700) => page.waitForTimeout(ms);

// A drawn pointer, since screenshots leave out the real one. It follows mouse events and dips on a press.
async function showPointer(page: Page) {
  await page.evaluate(() => {
    const dot = document.createElement('div');
    dot.setAttribute('aria-hidden', 'true');
    dot.style.cssText = 'position:fixed;left:0;top:0;z-index:99999;pointer-events:none;transition:transform .08s ease;'
      + 'transform:translate(640px,420px)';
    dot.innerHTML = '<svg width="22" height="26" viewBox="0 0 22 26"><path d="M2 2v19l5-5 3.5 8 3.5-1.6-3.5-7.8H17z"'
      + ' fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.body.append(dot);
    const at = (e: MouseEvent, scale: number) => { dot.style.transform = `translate(${e.clientX - 2}px,${e.clientY - 2}px) scale(${scale})`; };
    document.addEventListener('mousemove', (e) => at(e, 1), true);
    document.addEventListener('mousedown', (e) => at(e, 0.82), true);
    document.addEventListener('mouseup', (e) => at(e, 1), true);
  });
}

let pointer = { x: 640, y: 420 };

/** Glides the pointer to the middle of `target` at a hand's pace, then clicks it. */
async function press(page: Page, target: Locator) {
  const box = await target.boundingBox();
  if (!box) throw new Error('nothing to click');
  const to = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  const steps = 8;
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
    await page.mouse.move(pointer.x + (to.x - pointer.x) * ease, pointer.y + (to.y - pointer.y) * ease);
    await page.waitForTimeout(10);
  }
  pointer = to;
  await page.mouse.down();
  await page.waitForTimeout(70);
  await page.mouse.up();
}

/** Usage demo of docs/ui-redesign/mockups/b-action-deck.html: build a shortcut for a key, look at a knob, try the 2020. */
export const actionDeckDemo: Demo = {
  target: { mockup: 'b-action-deck.html' },
  async run(page) {
    pointer = { x: 640, y: 420 };
    await showPointer(page);
    const sheet = page.locator('#sheet');
    const builder = page.getByRole('region', { name: 'Action builder' });
    await pause(page, 400);

    await press(page, page.getByRole('button', { name: 'Key 2, Paste' }));
    await expect(sheet.getByRole('heading', { name: 'Paste' })).toBeVisible();
    await pause(page, 650);

    await press(page, page.getByRole('button', { name: 'Keyboard shortcut' }));
    await expect(builder.getByRole('heading', { name: 'Keyboard shortcut' })).toBeVisible();
    await pause(page, 450);
    await press(page, builder.getByRole('button', { name: 'Ctrl', exact: true }));
    await pause(page, 250);
    await press(page, builder.getByRole('button', { name: 'Shift', exact: true }));
    await pause(page, 350);
    await press(page, builder.locator('[data-keyw]'));
    await pause(page, 450);
    await page.keyboard.press('v');
    await expect(builder.locator('#bCode')).toHaveText('CONTROL SHIFT v');
    await pause(page, 550);
    await press(page, builder.getByRole('button', { name: 'Add to On press' }));
    await expect(sheet.locator('#codeList li').last()).toContainText('CONTROL SHIFT v');
    await pause(page, 850);

    await press(page, page.locator('[data-pad]').getByRole('button', { name: /^Upper knob/ }));
    await expect(sheet.getByRole('heading', { name: 'Upper knob' })).toBeVisible();
    await pause(page, 550);
    await press(page, sheet.getByRole('button', { name: /^Turn left/ }));
    await pause(page, 650);

    const models = page.getByRole('group', { name: /^Mockup only/ });
    await press(page, models.getByRole('button', { name: '2020' }));
    await expect(page.locator('#keys .cap')).toHaveCount(15);
    await pause(page, 850);
    await press(page, models.getByRole('button', { name: 'Pro' }));
    await expect(page.locator('#keys .cap')).toHaveCount(20);
    await pause(page, 400);
  },
};
