import { expect, test } from '@playwright/test';

// The audit's §3.2 "Pick a profile" and "Check it" targets: each row of the profile list shows the profile's colour and
// key count, and a script error shows as a problem count on its row until the script is fixed.
test('a profile row shows its colour, its key count and a problem count that follows the script check', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();

  const list = page.getByRole('tablist', { name: 'Profiles' });
  const shortcuts = list.getByRole('tab', { name: 'Shortcuts', exact: true });
  const row = page.locator('.profile-row').filter({ has: page.getByRole('tab', { name: 'Shortcuts', exact: true }) });
  await expect(shortcuts).toHaveAccessibleDescription('1 key');
  // The swatch is the tab's ::before, drawn in the profile's colour (#355486).
  await expect.poll(() => shortcuts.evaluate((tab) => getComputedStyle(tab, '::before').backgroundColor))
    .toBe('rgb(53, 84, 134)');
  await expect(row.locator('.profile-keycount')).toBeVisible();
  await expect(row.locator('.profile-keycount')).toHaveText('1 key');
  await expect(row.locator('.profile-problems')).toHaveCount(0);

  await page.getByRole('list', { name: 'Keys of Shortcuts' }).getByRole('button', { name: 'Copy, Key 1' }).click();
  await page.getByRole('tab', { name: 'Script' }).click();
  const script = page.getByRole('region', { name: 'Script' });
  const check = script.getByRole('status');
  await script.getByRole('textbox', { name: 'On Press script' }).click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nNOPE');
  await expect(check).toHaveText('Unknown command: NOPE');
  await expect(shortcuts).toHaveAccessibleDescription('1 key, 1 problem: Save stops on them');
  await expect(row.locator('.profile-problems')).toBeVisible();
  await expect(row.locator('.profile-problems')).toHaveText('1');

  await page.keyboard.press('Control+z');
  await expect(check).toHaveText('Code seems OK...');
  await expect(shortcuts).toHaveAccessibleDescription('1 key');
  await expect(row.locator('.profile-problems')).toHaveCount(0);
});
