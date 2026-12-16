import { expect, type Locator, type Page, test } from '@playwright/test';

// F18 R4: the pad is drawn as the hardware, and a landscape profile turns the whole case a quarter to the left.
async function openFolder(page: Page, pro: boolean) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: pro ? 'Use on Pro' : 'Use on 2020' }).click();
  await expect(page.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();
}

async function centre(slot: Locator): Promise<{ x: number; y: number }> {
  const box = (await slot.boundingBox())!;
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** Same row or column: a turned case may place caps a subpixel apart. */
const near = (a: number, b: number) => Math.abs(a - b) <= 1;

test('a Pro is drawn with its keys, knob actions and module, and turns a quarter left for landscape', async ({ page }) => {
  await openFolder(page, true);
  const pad = page.getByRole('group', { name: 'duckyPad Pro' });
  const key = (n: number, name = 'empty') => pad.getByRole('button', { name: `Key ${n}, ${name}` });
  await expect(pad.getByRole('listitem')).toHaveCount(20);
  await expect(page.getByRole('list', { name: /^Knob \d actions$/ }).getByRole('listitem')).toHaveCount(6);
  await expect(page.getByRole('list', { name: 'Expansion channels' }).getByRole('listitem')).toHaveCount(8);

  // Upright: key 1 top left, key 4 top right, key 17 bottom left.
  const [one, four, seventeen] = await Promise.all([centre(key(1, 'Copy')), centre(key(4)), centre(key(17))]);
  expect(one.y).toBeCloseTo(four.y, 0);
  expect(one.x).toBeLessThan(four.x);
  expect(seventeen.x).toBeCloseTo(one.x, 0);
  expect(seventeen.y).toBeGreaterThan(one.y);

  await page.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Rotate', exact: true })).toHaveAttribute('aria-pressed', 'true');
  // A quarter turn left: key 4 top left, key 1 bottom left, key 20 top right.
  await expect.poll(async () => {
    const [a, d, t] = await Promise.all([centre(key(1, 'Copy')), centre(key(4)), centre(key(20))]);
    return near(a.x, d.x) && a.y > d.y && near(t.y, d.y) && t.x > d.x;
  }).toBe(true);

  const action = page.getByRole('button', { name: /^Encoder 1 turn left/ });
  await action.click();
  await expect(action).toHaveAttribute('aria-pressed', 'true');
});

test('a 2020 is drawn with 15 keys and no knobs or module', async ({ page }) => {
  await openFolder(page, false);
  const pad = page.getByRole('group', { name: 'duckyPad 2020' });
  await expect(pad.getByRole('listitem')).toHaveCount(15);
  await expect(page.getByRole('list', { name: /^Knob \d actions$/ })).toHaveCount(0);
  await expect(page.getByRole('list', { name: 'Expansion channels' })).toHaveCount(0);
});
