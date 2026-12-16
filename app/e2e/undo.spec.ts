import { expect, test } from '@playwright/test';
import { openFolder, palette, profileNames } from './helpers';

// Owner round 2, items 20 and 35: Ctrl+Z, Ctrl+Shift+Z, the status bar's Undo and Redo and the palette undo the app's
// edits outside the code editor (the core's history, `State.history`); inside the code editor Ctrl+Z stays text undo.

const unsaved = (page: import('@playwright/test').Page) => page.getByText(/^(\d+ )?[Uu]nsaved$/);

test('a key made on an empty slot goes away with one Ctrl+Z outside the editor, and comes back with Ctrl+Shift+Z', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 3, empty' }).click();
  const script = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
  await expect(script).toBeFocused();
  await page.keyboard.type('STRING hi');
  const made = page.getByRole('button', { name: /^Key 3, (?!empty)/ });
  await expect(made).toBeVisible();
  await expect(page.getByRole('button', { name: 'Undo new key' })).toBeEnabled();

  // Ctrl+Z in the code editor is the editor's own text undo: the key stays.
  await page.keyboard.press('ControlOrMeta+z');
  await expect(made).toBeVisible();

  // Outside the editor (the pad has the focus) one Ctrl+Z takes the new key away, its script included.
  await made.focus();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(page.getByRole('button', { name: 'Key 3, empty' })).toBeVisible();
  await expect(unsaved(page)).toHaveCount(0);

  await page.keyboard.press('ControlOrMeta+Shift+z');
  await expect(made).toBeVisible();
  await expect(page.getByRole('button', { name: 'Undo new key' })).toBeEnabled();
});

test('the status bar Undo and Redo and the palette take back profile edits, step by step', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const before = await profileNames(page).allTextContents();
  await palette(page, 'new profile', /^New profile/);
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox').fill('Fresh');
  await dialog.getByRole('button', { name: /^(Add|Create|OK|New profile)/ }).click();
  await expect(profileNames(page)).toContainText(['Fresh']);

  const undo = page.getByRole('button', { name: 'Undo new profile' });
  await undo.click();
  await expect(profileNames(page)).toHaveText(before);
  await expect(page.getByRole('button', { name: 'Undo', exact: true })).toBeDisabled();

  await palette(page, 'redo', /^Redo new profile/);
  await expect(profileNames(page)).toContainText(['Fresh']);
});
