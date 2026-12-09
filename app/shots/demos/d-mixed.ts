import { expect, type Locator, type Page } from '@playwright/test';
import type { Demo } from './types';

interface Point {
  x: number;
  y: number;
}

const pause = (page: Page, ms = 700) => page.waitForTimeout(ms);

/** Screenshots carry no mouse pointer, so the demo draws a small one that follows the mouse and dips on a press. */
async function showPointer(page: Page, at: Point) {
  await page.evaluate(({ x, y }) => {
    const dot = document.createElement('div');
    dot.setAttribute('aria-hidden', 'true');
    dot.innerHTML = '<svg width="15" height="18" viewBox="0 0 20 24"><path d="M2 1.5v17.5l4.6-4.3 3.1 7 3-1.4-3.1-6.8h6.4Z" fill="#fff" stroke="#24262B" stroke-width="1.5" stroke-linejoin="round"/></svg>';
    Object.assign(dot.style, {
      position: 'fixed', left: `${x}px`, top: `${y}px`, zIndex: '9999', pointerEvents: 'none',
      transition: 'transform .1s', transformOrigin: '2px 2px', filter: 'drop-shadow(0 1px 1.5px rgba(0,0,0,.3))',
    });
    document.body.append(dot);
    addEventListener('mousemove', (e) => { dot.style.left = `${e.clientX}px`; dot.style.top = `${e.clientY}px`; }, true);
    addEventListener('mousedown', () => { dot.style.transform = 'scale(.86)'; }, true);
    addEventListener('mouseup', () => { dot.style.transform = ''; }, true);
  }, at);
  await page.mouse.move(at.x, at.y);
}

/** Glides from `from` to the middle of `target` at a hand's pace, then clicks there. Returns where it clicked. */
async function press(page: Page, from: Point, target: Locator): Promise<Point> {
  const box = await target.boundingBox();
  if (!box) throw new Error('demo target is not on screen');
  const to = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  const steps = 7;
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = t * t * (3 - 2 * t);
    await page.mouse.move(from.x + (to.x - from.x) * ease, from.y + (to.y - from.y) * ease);
    await page.waitForTimeout(10);
  }
  await page.mouse.down();
  await page.waitForTimeout(70);
  await page.mouse.up();
  return to;
}

/**
 * Usage demo of docs/ui-redesign/mockups/d-mixed.html: build Ctrl+Shift+V for a key with the action
 * builder and add it to the script, jump from the status bar's error count to the typo and fix it,
 * look at the upper knob, then preview the 2020 and back.
 */
export const mixedDemo: Demo = {
  target: { mockup: 'd-mixed.html' },
  async run(page) {
    const builder = page.getByRole('region', { name: 'Action builder' });
    const errors = page.locator('#st-err');
    let at: Point = { x: 700, y: 430 };
    await showPointer(page, at);
    await pause(page, 400);

    // A named key with no script yet: the Key tab opens on the action builder.
    at = await press(page, at, page.locator('#keys').getByRole('button', { name: 'Key 19, Plain Paste' }));
    await expect(page.locator('#sel-title')).toHaveText('Key 19 · Plain Paste');
    await pause(page, 600);

    // Keyboard shortcut: hold Ctrl and Shift, then press V.
    at = await press(page, at, builder.getByRole('button', { name: 'Keyboard shortcut' }));
    await pause(page, 400);
    at = await press(page, at, builder.getByRole('button', { name: 'Ctrl', exact: true }));
    await pause(page, 250);
    at = await press(page, at, builder.getByRole('button', { name: 'Shift', exact: true }));
    await pause(page, 350);
    at = await press(page, at, builder.locator('[data-keyw]'));
    await pause(page, 450);
    await page.keyboard.press('v');
    await expect(page.locator('#b-code')).toHaveText('CONTROL SHIFT v');
    await pause(page, 550);

    // Add to On press: the line lands at the end of the script and flashes; the unsaved count goes up.
    at = await press(page, at, builder.getByRole('button', { name: 'Add to On press' }));
    await expect(page.locator('#code li').last()).toContainText('CONTROL SHIFT v');
    await expect(page.locator('#st-uns')).toContainText('3');
    await pause(page, 750);

    // The status bar's error count opens Key 1's script at the typo: DEALY becomes DELAY.
    at = await press(page, at, errors);
    await expect(page.getByRole('tab', { name: 'Script' })).toHaveAttribute('aria-selected', 'true');
    await pause(page, 550);
    await page.keyboard.press('ArrowLeft');
    await pause(page, 120);
    await page.keyboard.press('Backspace');
    await pause(page, 90);
    await page.keyboard.press('Backspace');
    await pause(page, 120);
    await page.keyboard.type('LA', { delay: 60 });
    await expect(errors).toContainText('Every key compiles');
    await expect(page.locator('#plist .perr')).toHaveCount(0);
    await pause(page, 700);

    // The upper knob: its three actions in the inspector.
    at = await press(page, at, page.getByRole('button', { name: 'Upper knob, RE1', exact: true }));
    await pause(page, 800);

    // The same profile on a duckyPad 2020, then back to the Pro.
    const dp20 = page.getByRole('checkbox', { name: 'Preview as duckyPad 2020' });
    at = await press(page, at, dp20);
    await expect(page.locator('#keys .cap')).toHaveCount(15);
    await pause(page, 800);
    await press(page, at, dp20);
    await expect(page.locator('#keys .cap')).toHaveCount(20);
    await pause(page, 500);
  },
};
