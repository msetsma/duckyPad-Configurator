import type { Locator, Page } from '@playwright/test';
import type { Demo } from './types';

interface Point {
  x: number;
  y: number;
}

const pause = (page: Page, ms = 700) => page.waitForTimeout(ms);

/** Screenshots carry no mouse pointer, so the demo draws one that follows the mouse and pulses on a click. */
async function showPointer(page: Page, at: Point) {
  await page.evaluate(({ x, y }) => {
    const dot = document.createElement('div');
    dot.innerHTML = '<svg width="20" height="22" viewBox="0 0 20 22"><path d="M2 1.5v16.2l4.3-4 2.9 6.6 2.9-1.3-2.9-6.4h6.1Z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    Object.assign(dot.style, {
      position: 'fixed', left: `${x}px`, top: `${y}px`, zIndex: '9999', pointerEvents: 'none',
      transition: 'transform .12s', transformOrigin: '2px 2px', filter: 'drop-shadow(0 1px 2px rgba(0,0,0,.35))',
    });
    document.body.append(dot);
    addEventListener('mousemove', (e) => { dot.style.left = `${e.clientX}px`; dot.style.top = `${e.clientY}px`; }, true);
    addEventListener('mousedown', () => { dot.style.transform = 'scale(.82)'; }, true);
    addEventListener('mouseup', () => { dot.style.transform = ''; }, true);
  }, at);
  await page.mouse.move(at.x, at.y);
}

/** Moves the mouse to a point of the target (its centre by default) as a hand would, then clicks there. */
async function clickOn(page: Page, from: Point, target: Locator, at?: (box: Point & { width: number; height: number }) => Point): Promise<Point> {
  const box = await target.boundingBox();
  if (!box) throw new Error('demo target is not on screen');
  const position = at ? at(box) : { x: box.width / 2, y: box.height / 2 };
  const to = { x: box.x + position.x, y: box.y + position.y };
  const steps = 6;
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = t * t * (3 - 2 * t);
    await page.mouse.move(from.x + (to.x - from.x) * ease, from.y + (to.y - from.y) * ease);
    await page.waitForTimeout(8);
  }
  await page.waitForTimeout(50);
  await target.click({ position });
  return to;
}

async function tap(page: Page, key: string, times = 1, gap = 70) {
  for (let i = 0; i < times; i++) {
    await page.keyboard.press(key);
    await page.waitForTimeout(gap);
  }
}

/** Usage demo of docs/ui-redesign/mockups/c-editor-first.html: fix a flagged typo, open a key from the
 *  pad map, show both scripts and add a line, view it as a 2020, Go to a key in another profile, turn it. */
export const editorFirstDemo: Demo = {
  target: { mockup: 'c-editor-first.html' },
  async run(page) {
    const map = page.getByRole('region', { name: 'Pad map' });
    const onPress = page.getByRole('textbox', { name: 'On press script' });
    const onRelease = page.getByRole('textbox', { name: 'On release script' });
    let at: Point = { x: 760, y: 560 };
    await showPointer(page, at);
    await pause(page, 500);

    // Line 6 is flagged: OLED_CPRNT. Click between R and N and type the missing I.
    at = await clickOn(page, at, onPress.locator('[data-line="5"] .bad-tok'), (box) => ({ x: (box.width * 8) / 10, y: box.height / 2 }));
    await pause(page, 250);
    await page.keyboard.type('I', { delay: 60 });
    await pause(page, 800);

    // Open key 10 from the pad map.
    at = await clickOn(page, at, map.getByRole('button', { name: 'Key 10 Talk' }));
    await pause(page, 500);

    // Show the release script under the press script and add a line to it.
    at = await clickOn(page, at, page.getByRole('button', { name: 'Both', exact: true }));
    await pause(page, 350);
    at = await clickOn(page, at, onRelease.locator('[data-line="2"]'));
    await tap(page, 'Enter', 1, 60);
    await page.keyboard.type('OLED_RESTORE', { delay: 55 });
    await pause(page, 450);

    // The same profile drawn as a duckyPad 2020, then back to the Pro.
    at = await clickOn(page, at, page.getByRole('button', { name: /show as duckyPad 2020/ }));
    await pause(page, 1200);
    at = await clickOn(page, at, page.getByRole('button', { name: /show as duckyPad Pro/ }));
    await pause(page, 300);

    // Ctrl+P: go to a key in another profile.
    await page.keyboard.press('Control+p');
    await page.keyboard.type('vol', { delay: 90 });
    await pause(page, 750);
    await page.keyboard.press('Enter');
    await pause(page, 450);

    // Landscape turns the pad a quarter to the left.
    await clickOn(page, at, page.getByRole('switch', { name: 'Landscape' }));
    await pause(page, 800);
  },
};
