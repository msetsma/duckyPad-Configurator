import { expect, type Page, test } from '@playwright/test';
import { profileTab, scriptCheck } from './helpers';

// F18 R3, F24 B2: the shell's regions have fixed places. The pad stays where it is while the user edits it (UA-2,
// UA-3), and a 900x640 window shows every control (UA-1).
async function openFolder(page: Page, pro = true) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: pro ? 'Use on Pro' : 'Use on 2020' }).click();
  await expect(page.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();
}

const keys = (page: Page) => page.getByRole('list', { name: 'Keys', exact: true });

for (const [width, height, pro] of [[1280, 800, true], [900, 640, true], [1280, 800, false], [900, 640, false]] as const) {
  test(`the pad stays in place while a key is edited, ${pro ? 'Pro' : '2020'} at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openFolder(page, pro);
    const first = await keys(page).boundingBox();
    const unmoved = async (step: string) => expect(await keys(page).boundingBox(), step).toEqual(first);

    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await expect(page.getByRole('group', { name: 'Key', exact: true })).toBeVisible();
    await unmoved('a key selected');
    const press = page.getByRole('textbox', { name: 'On Press script' });
    await press.click();
    await page.keyboard.press('Control+End');
    await page.keyboard.type('\nNOT_A_COMMAND');
    await expect(scriptCheck(page)).toContainText('NOT_A_COMMAND');
    await unmoved('a script error');
    await profileTab(page, 'Media').click();
    await expect(page.getByRole('heading', { name: 'Media' })).toBeVisible();
    await unmoved('another profile');
    await profileTab(page, 'Shortcuts').click();
    await page.getByRole('button', { name: 'Key 1, Copy' }).dragTo(page.getByRole('button', { name: 'Key 6, empty' }));
    await expect(page.getByRole('button', { name: 'Undo move key' })).toBeVisible();
    await unmoved('a swap with its Undo button');
    await page.getByRole('button', { name: 'Key menu' }).click();
    await expect(page.getByRole('menuitem').first()).toBeVisible();
    await unmoved('the key menu open');
    await page.keyboard.press('Escape');
    // The script error stops Save with a message; the busy overlay and the dialog sit over the pad.
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(page.getByRole('alertdialog')).toBeVisible();
    await expect(page.getByTestId('busy-overlay')).toBeVisible();
    await unmoved('Save with its question');
  });
}

test('a 900x640 window shows every control of the shell', async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 640 });
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const controls = [
    ...['Edit profiles', 'Device', 'Settings'].map((name) => page.getByRole('navigation', { name: 'Rooms' }).getByRole('button', { name })),
    page.getByRole('button', { name: /^User header:/ }),
    page.getByRole('button', { name: 'New profile' }),
    page.getByRole('button', { name: 'Profile actions' }),
    ...['Shortcuts', 'Media'].map((name) => profileTab(page, name)),
    page.getByRole('tablist', { name: 'Editor tabs' }).getByRole('tab'),
    page.getByRole('button', { name: 'Split editor', exact: true }),
    ...['On Press', 'On Release'].map((name) => page.getByRole('tab', { name, exact: true })),
    page.getByRole('textbox', { name: 'Key name', exact: true }),
    // A narrow strip hides the label: the button is named by its title then.
    page.getByRole('button', { name: 'Actions', exact: true }),
    page.getByRole('button', { name: 'Key menu' }),
    page.getByRole('button', { name: /^Problems/ }),
    ...['Open folder', 'Connect', 'Save'].map((name) => page.getByRole('button', { name, exact: true })),
  ];
  for (const control of controls) await expect(control).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(900);
  // Nothing hides in a scrolled-away part of the fixed regions.
  for (const region of ['.rail', '.statusbar']) {
    const box = page.locator(region);
    expect(await box.evaluate((el) => el.scrollWidth - el.clientWidth), region).toBeLessThanOrEqual(0);
    expect(await box.evaluate((el) => el.scrollHeight - el.clientHeight), region).toBeLessThanOrEqual(0);
  }
});

// UA-1, F24: in a short window the drawn pad shrinks to fit the navigator's pad pane, so the pad and Rotate show
// without scrolling, upright and turned, on the 2020 and the Pro. A key never gets smaller than 30 px; only
// what is under the pad (the hint, the Pro's knob actions and module strip) may need the pane to scroll.
const KEY_MIN = 30;
for (const pro of [false, true]) {
  test(`a 900x640 window shows the whole ${pro ? 'Pro' : '2020'} pad and Rotate without scrolling`, async ({ page }) => {
    await page.setViewportSize({ width: 900, height: 640 });
    await openFolder(page, pro);
    const pane = page.locator('.pad-stage');
    const rotate = page.getByRole('button', { name: 'Rotate', exact: true });
    for (const landscape of [false, true]) {
      if (landscape) {
        await rotate.click();
        await expect(rotate).toHaveAttribute('aria-pressed', 'true');
      }
      const caps = await keys(page).getByRole('listitem').all();
      expect(caps).toHaveLength(pro ? 20 : 15);
      const shown = [page.getByRole('group', { name: pro ? 'duckyPad Pro' : 'duckyPad 2020' }), rotate, ...caps];
      // Wait out the quarter turn, then nothing of it may lie outside the pane as it is, unscrolled.
      await expect(async () => {
        const view = (await pane.boundingBox())!;
        for (const element of shown) {
          const box = (await element.boundingBox())!;
          expect(box.y).toBeGreaterThanOrEqual(view.y);
          expect(box.y + box.height).toBeLessThanOrEqual(view.y + view.height);
          expect(box.x).toBeGreaterThanOrEqual(view.x);
          expect(box.x + box.width).toBeLessThanOrEqual(view.x + view.width);
        }
      }).toPass();
      expect(await pane.evaluate((el) => el.scrollTop)).toBe(0);
      expect(await pane.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
      for (const element of shown) await expect(element).toBeInViewport({ ratio: 1 });
      for (const cap of caps) {
        const box = (await cap.boundingBox())!;
        expect(Math.min(box.width, box.height), 'key size').toBeGreaterThanOrEqual(KEY_MIN - 0.5);
      }
    }
  });
}

test('a window too short for the pad keeps its keys at 30 px, and the pad pane scrolls to the rest', async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 480 });
  await openFolder(page);
  const pane = page.locator('.pad-stage');
  expect(await pane.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeGreaterThan(0);
  expect(await pane.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
  for (const cap of await keys(page).getByRole('listitem').all()) {
    const box = (await cap.boundingBox())!;
    expect(Math.round(Math.min(box.width, box.height)), 'key size').toBe(KEY_MIN);
    await cap.scrollIntoViewIfNeeded();
    await expect(cap).toBeInViewport({ ratio: 0.98 }); // a scrolled pane may stop a fraction of a pixel short
  }
});
