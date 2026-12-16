import { expect, test, type Page } from '@playwright/test';
import { keyMenu, profileTab } from './helpers';

// F22c: copy a key and paste it into another profile, with its colour and both scripts; Ctrl+Z and Undo paste take a
// paste back, the key it replaced included. The clipboard is the core's (`State.clipboard`), never the OS's.
async function openFolder(page: Page) {
  await page.goto('/');
  // Four profiles: the two samples, then Photoshop (keys 1 to 3) and Zoom.
  await page.evaluate(() => { window.__fakeCore!.profileCount = 4; });
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  // The keys show before Open folder ends; until it ends the page sends nothing, so a key press would be lost.
  await expect(page.getByRole('button', { name: 'Open folder', exact: true })).toBeEnabled();
}

/**
 * Click a slot and wait for the core's reply: until it comes the page sends nothing, and a shortcut does nothing. A
 * click puts the cursor in the key's script (J1), so the key takes the focus back for the pad's own Ctrl+C, V and Z.
 */
async function selectSlot(page: Page, name: string) {
  const slot = page.getByRole('button', { name });
  await slot.click();
  await expect(slot).toHaveAttribute('aria-pressed', 'true');
  await expect(slot).not.toHaveAttribute('aria-disabled');
  await slot.focus();
}

const sent = (page: Page, name: string) =>
  page.evaluate((wanted) => window.__fakeCore!.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === wanted ? [m.command] : [])), name);

test('copy key 3 of one profile, paste it into an empty slot of another, and undo with Ctrl+Z', async ({ page }) => {
  await openFolder(page);
  const question = page.getByRole('alertdialog');
  const script = page.getByRole('region', { name: 'Script' });

  // Profile A: give key 3 its own colour and an On Release script, so the paste has all of a key to carry.
  await profileTab(page, 'Photoshop').click();
  await page.getByRole('button', { name: 'Key 3, Undo' }).click();
  await keyMenu(page, 'Use a color of its own');
  await page.getByRole('button', { name: 'Key color' }).click();
  const picker = page.getByRole('dialog', { name: 'Key color for Undo' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#ff0000');
  await picker.getByRole('button', { name: 'Apply' }).click();
  await expect(picker).toHaveCount(0);
  // B214: the tab changes before its script check replies. Finish that check mid-keystroke.
  await page.evaluate(() => {
    const core = window.__fakeCore!;
    const send = core.send.bind(core);
    core.send = async (message) => {
      if (message.type === 'cmd' && message.command.name === 'check_script') {
        core.send = send;
        await new Promise((resolve) => document.addEventListener('input', resolve, { once: true }));
      }
      return send(message);
    };
  });
  await script.getByRole('tab', { name: 'On Release' }).click();
  await question.getByRole('button', { name: 'OK' }).click();
  const release = script.getByRole('textbox', { name: 'On Release script' });
  await release.click();
  await page.keyboard.type('S');
  await expect(script.getByRole('tab', { name: 'On Press' })).toBeEnabled();
  await expect(release).toBeFocused();
  await page.keyboard.type('TRING up');
  // Ctrl+C in the script box is the box's own copy.
  await page.keyboard.press('ControlOrMeta+c');
  expect(await sent(page, 'copy_key')).toEqual([]);

  // Copy from the grid: the typed release script goes to the core first.
  await selectSlot(page, 'Key 3, Undo');
  await page.keyboard.press('ControlOrMeta+c');
  await expect.poll(() => sent(page, 'copy_key')).toEqual([{ name: 'copy_key', slot: 2 }]);

  // Profile B: paste into an empty slot.
  await profileTab(page, 'Media').click();
  await selectSlot(page, 'Key 3, empty');
  await page.keyboard.press('ControlOrMeta+v');
  const pasted = page.getByRole('button', { name: 'Key 3, Undo' });
  await expect(pasted).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('li[data-slot="2"]')).toHaveCSS('--c', '#ff0000');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
  await expect(script.getByRole('textbox', { name: 'On Press script' })).toHaveText('STRING Undo');
  await script.getByRole('tab', { name: 'On Release, has a script' }).click();
  await expect(script.getByRole('textbox', { name: 'On Release script' })).toHaveText('STRING up');

  // Ctrl+Z on the grid takes the paste back: the slot is empty again.
  await selectSlot(page, 'Key 3, Undo');
  await page.keyboard.press('ControlOrMeta+z');
  await expect(page.getByRole('button', { name: 'Key 3, empty' })).toBeVisible();
  expect(await sent(page, 'paste_key')).toEqual([{ name: 'paste_key', slot: 2 }]);
});

test('paste over a key replaces it, and Undo paste brings it back with its script', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const paste = page.getByRole('menuitem', { name: /^Paste key/ });
  await page.getByRole('button', { name: 'Key menu' }).click();
  await expect(paste).toHaveAttribute('aria-disabled', 'true');
  await page.keyboard.press('Escape');
  await keyMenu(page, 'Copy key');

  await profileTab(page, 'Media').click();
  await page.getByRole('button', { name: 'Key 1, Play' }).click();
  await page.getByRole('button', { name: 'Key menu' }).click();
  await expect(paste).not.toHaveAttribute('aria-disabled', 'true');
  await expect(paste).toHaveAttribute('title', 'Replace Play with Copy (Undo paste brings it back)');
  await paste.click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
  const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
  await expect(press).toHaveText('CONTROL c');

  await page.getByRole('button', { name: 'Undo paste' }).click();
  await expect(page.getByRole('button', { name: 'Key 1, Play' })).toHaveAttribute('aria-pressed', 'true');
  await expect(press).toHaveText('MK_PLAY');
  await expect(page.getByRole('button', { name: 'Undo paste' })).toHaveCount(0);
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);
});

test('text selected with the mouse keeps its own Ctrl+C and Ctrl+V; a clicked key takes them back', async ({ page }) => {
  await openFolder(page);
  await selectSlot(page, 'Key 1, Copy');
  await keyMenu(page, 'Copy key');
  await expect.poll(() => sent(page, 'copy_key')).toHaveLength(1);
  // Text on the page that is not in a box: the profile count over the list.
  await page.getByText(/^\d+ of 63$/).click({ clickCount: 3 });
  await page.keyboard.press('ControlOrMeta+v');
  // The selection stays when a key is clicked (Chromium), but the focused key wins.
  await selectSlot(page, 'Key 3, empty');
  await page.keyboard.press('ControlOrMeta+v');
  await expect(page.getByRole('button', { name: 'Key 3, Copy' })).toBeVisible();
  expect(await sent(page, 'paste_key')).toEqual([{ name: 'paste_key', slot: 2 }]);
});
