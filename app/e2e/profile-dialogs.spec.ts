import { expect, test, type Page } from '@playwright/test';

async function openFolder(page: Page) {
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Open folder' })).toBeEnabled();
}

/** Runs the palette's first entry that matches `text`. */
async function palette(page: Page, text: string, entry: RegExp) {
  await expect(page.getByRole('button', { name: 'Profile actions' })).toBeEnabled(); // no command waits for its reply
  await page.keyboard.press('ControlOrMeta+k');
  const dialog = page.getByRole('dialog', { name: 'Command palette' });
  await expect(dialog.getByRole('combobox')).toBeFocused();
  await page.keyboard.type(text);
  await expect(dialog.getByRole('option').first()).toHaveAccessibleName(entry);
  await page.keyboard.press('Enter');
}

const selectedTab = (page: Page) => page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab', { selected: true });

// B209: a profile dialog hands the focus back to the selected profile's tab, from the palette and from the menu alike.
test('a profile dialog returns the focus to the selected tab when it closes', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const rename = page.getByRole('dialog', { name: 'Rename profile' });

  await palette(page, 'rename', /^Rename profile/);
  await expect(rename.getByRole('textbox')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(rename).toHaveCount(0);
  await expect(selectedTab(page)).toBeFocused();

  await palette(page, 'position', /^Move profile to position/);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Move to position' })).toHaveCount(0);
  await expect(selectedTab(page)).toBeFocused();

  await page.getByRole('button', { name: 'Profile actions' }).click();
  await page.getByRole('menuitem', { name: 'Rename', exact: true }).click();
  await rename.getByRole('button', { name: 'Cancel' }).click();
  await expect(selectedTab(page)).toBeFocused();

  // New selects the new profile after the dialog closes; the focus follows the selection.
  await palette(page, 'new profile', /^New profile/);
  await page.keyboard.type('Fresh');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('tab', { name: 'Fresh', exact: true })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('tab', { name: 'Fresh', exact: true })).toBeFocused();
});

// B211: the narrow layout hides the open profile's keys, so the tab after the open one follows it at the row gap.
test('the narrow profile list leaves no empty row under the open tab', async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 640 });
  await page.goto('/');
  await openFolder(page);
  const rows = page.locator('.profile-row');
  await expect(rows.first()).toHaveAttribute('data-open', '');
  const open = await rows.nth(0).boundingBox();
  const next = await rows.nth(1).boundingBox();
  // The list's row gap is 2 px; an empty row in between doubles it.
  expect(next!.y - (open!.y + open!.height)).toBeLessThanOrEqual(2.5);
});
