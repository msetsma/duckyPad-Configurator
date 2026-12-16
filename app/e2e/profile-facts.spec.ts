import { expect, test } from '@playwright/test';
import { openFolder, profileTab, scriptCheck } from './helpers';

// The audit's §3.2 "Pick a profile" and "Check it" targets: each row of the profile list shows the profile's colour and
// key count, and a script error shows as a problem count on its row until the script is fixed.
test('a profile row shows its colour, its key count and a problem count that follows the script check', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);

  const shortcuts = profileTab(page, 'Shortcuts');
  await expect(shortcuts).toHaveAccessibleDescription('1 key');
  // The swatch is drawn in the profile's colour (#355486).
  await expect(shortcuts.locator('.swatch')).toHaveCSS('background-color', 'rgb(53, 84, 134)');
  await expect(shortcuts.locator('.profile-keycount')).toBeVisible();
  await expect(shortcuts.locator('.profile-keycount')).toHaveText('1');
  await expect(shortcuts.locator('.profile-keycount')).toHaveAttribute('title', '1 key');
  await expect(shortcuts.locator('.profile-problems')).toHaveCount(0);

  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
  await press.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nNOPE');
  await expect(scriptCheck(page)).toHaveText(/^Not valid \(line \d+\): Unknown command: NOPE$/);
  await expect(shortcuts).toHaveAccessibleDescription('1 key, 1 problem: Save stops on them');
  await expect(shortcuts.locator('.profile-problems')).toBeVisible();
  await expect(shortcuts.locator('.profile-problems')).toHaveText('1');

  await page.keyboard.press('Control+z');
  await expect(scriptCheck(page)).toHaveText('Valid');
  await expect(shortcuts).toHaveAccessibleDescription('1 key');
  await expect(shortcuts.locator('.profile-problems')).toHaveCount(0);
});
