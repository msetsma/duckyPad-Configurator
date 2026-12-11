import type { Locator, Page } from '@playwright/test';

// Screenshots carry no mouse pointer, so a demo draws one that follows mouse events and dips on a
// press. A glide lasts several GIF frames (gif.ts captures one about every 120 ms), so the pointer
// is seen to travel instead of jumping.

const at = new WeakMap<Page, { x: number; y: number }>();

export async function showPointer(page: Page, x = 640, y = 420) {
  await page.evaluate(({ x, y }) => {
    const dot = document.createElement('div');
    dot.setAttribute('aria-hidden', 'true');
    dot.innerHTML = '<svg width="18" height="21" viewBox="0 0 20 24"><path d="M2 1.5v17.5l4.6-4.3 3.1 7 3-1.4-3.1-6.8h6.4Z" fill="#fff" stroke="#24262B" stroke-width="1.5" stroke-linejoin="round"/></svg>';
    Object.assign(dot.style, {
      position: 'fixed', left: `${x}px`, top: `${y}px`, zIndex: '99999', pointerEvents: 'none',
      transition: 'transform .1s', transformOrigin: '2px 2px', filter: 'drop-shadow(0 1px 2px rgba(0,0,0,.35))',
    });
    document.body.append(dot);
    addEventListener('mousemove', (e) => { dot.style.left = `${e.clientX}px`; dot.style.top = `${e.clientY}px`; }, true);
    addEventListener('mousedown', () => { dot.style.transform = 'scale(.84)'; }, true);
    addEventListener('mouseup', () => { dot.style.transform = ''; }, true);
  }, { x, y });
  await page.mouse.move(x, y);
  at.set(page, { x, y });
}

/** Glides from the last point to the middle of `target` over about `ms`, eased, then clicks it. */
export async function glideClick(page: Page, target: Locator, ms = 700) {
  const box = await target.boundingBox();
  if (!box) throw new Error('demo target is not on screen');
  const from = at.get(page) ?? { x: 640, y: 420 };
  const to = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  const start = Date.now();
  for (let t = 0; t < 1; ) {
    t = Math.min(1, (Date.now() - start) / ms);
    const ease = t * t * (3 - 2 * t);
    await page.mouse.move(from.x + (to.x - from.x) * ease, from.y + (to.y - from.y) * ease);
    await page.waitForTimeout(16);
  }
  at.set(page, to);
  await page.waitForTimeout(120);
  await page.mouse.down();
  await page.waitForTimeout(90);
  await page.mouse.up();
}
