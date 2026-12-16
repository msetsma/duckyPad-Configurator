import { expect, type Page, test } from '@playwright/test';
import { openFolder, palette, profileSettings, profileTab } from './helpers';

// A profile's own settings (colours, dimming, encoder sensitivity) sit in the "<name>: profile settings" dialog that
// the path row's profile step, the profile menu's Settings... and the palette open (F24 B2, J17). Each profile keeps
// its own.

/** Shows `profile`, picks its `key` and opens the profile's settings. */
async function settingsOf(page: Page, profile: string, key: string) {
  await profileTab(page, profile).click();
  await expect(profileTab(page, profile)).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('button', { name: key }).click();
  await expect(page.getByRole('button', { name: key })).toHaveAttribute('aria-pressed', 'true');
  return profileSettings(page, profile);
}

test('edit profile colors, dimming and encoder sensitivity on a Pro', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const question = page.getByRole('alertdialog');

  let settings = await settingsOf(page, 'Shortcuts', 'Key 1, Copy');
  const dim = settings.getByRole('checkbox', { name: 'Dim unused keys' });
  await dim.focus();
  await page.keyboard.press('Space');
  await expect(dim).not.toBeChecked();
  await expect(dim).not.toHaveAttribute('aria-readonly', 'true');
  await expect(dim).toBeFocused();
  await page.keyboard.press('Space');
  await expect(dim).toBeChecked();
  const background = settings.getByRole('button', { name: 'Background color' });
  await background.click();
  const picker = page.getByRole('dialog', { name: 'Background color for Shortcuts profile' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#fafafa');
  await picker.getByRole('button', { name: 'Apply' }).click();
  const keys = page.getByRole('list', { name: 'Keys', exact: true }).getByRole('listitem');
  await expect(keys.first()).toHaveCSS('--c', '#fafafa');
  await expect(keys.first()).toHaveCSS('color', 'rgb(0, 0, 0)');
  await expect(background).toBeFocused();
  await dim.click();
  await expect(keys.nth(1)).toHaveCSS('--c', '#fafafa');

  const upper = settings.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' });
  const lower = settings.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' });
  await upper.click();
  await expect(question).toContainText('Only for SMOOTH encoders!');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(upper).toBeChecked();
  await expect(lower).not.toBeChecked();
  await settings.getByRole('button', { name: 'Close' }).click();

  settings = await settingsOf(page, 'Media', 'Key 1, Play');
  await expect(upper).toHaveCount(0); // the dialog is the Media profile's now
  const mediaUpper = settings.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' });
  const mediaLower = settings.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' });
  await expect(mediaUpper).not.toBeChecked();
  await mediaLower.click();
  await expect(mediaLower).toBeChecked();
  await expect(question).toHaveCount(0);
  await settings.getByRole('button', { name: 'Close' }).click();

  settings = await settingsOf(page, 'Shortcuts', 'Key 1, Copy');
  await expect(settings.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' })).toBeChecked();
  await expect(settings.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' })).not.toBeChecked();
  await expect(settings.getByRole('checkbox', { name: 'Dim unused keys' })).not.toBeChecked();
  await expect(keys.first()).toHaveCSS('--c', '#fafafa');
  await settings.getByRole('button', { name: 'Close' }).click();
  settings = await settingsOf(page, 'Media', 'Key 1, Play');
  await expect(settings.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' })).not.toBeChecked();
  await expect(settings.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' })).toBeChecked();
});

test('a custom key-down color is turned on, picked and kept per profile', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  // With no key selected, the profile menu's Settings... and the palette open the same dialog.
  await page.getByRole('button', { name: 'Profile actions' }).click();
  await page.getByRole('menuitem', { name: 'Settings...', exact: true }).click();
  let settings = page.getByRole('dialog', { name: 'Shortcuts: profile settings' });
  const toggle = () => settings.getByRole('checkbox', { name: 'Custom key-down color' });
  const color = () => settings.getByRole('button', { name: 'Activation color' });
  await expect(toggle()).not.toBeChecked();
  await expect(color()).toBeDisabled();
  await toggle().click();
  await expect(toggle()).toBeChecked();
  await color().click();
  const picker = page.getByRole('dialog', { name: 'Activation color for Shortcuts profile' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#00ff00');
  await picker.getByRole('button', { name: 'Apply' }).click();
  await expect(picker).toHaveCount(0);
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
  await settings.getByRole('button', { name: 'Close' }).click();
  await expect(settings).toHaveCount(0);

  // Ctrl+digit, not the profile list, so the test outlives the list's markup. A shortcut does nothing while a reply
  // is due, and Open folder is off while one is.
  const openFolderButton = page.getByRole('button', { name: 'Open folder', exact: true });
  await expect(openFolderButton).toBeEnabled();
  await page.keyboard.press('Control+2');
  await expect(page.getByRole('heading', { name: 'Media', exact: true })).toBeVisible();
  await palette(page, 'profile settings', /^Profile settings/);
  settings = page.getByRole('dialog', { name: 'Media: profile settings' });
  await expect(toggle()).not.toBeChecked();
  await settings.getByRole('button', { name: 'Close' }).click();
  await expect(openFolderButton).toBeEnabled();
  await page.keyboard.press('Control+1');
  await expect(page.getByRole('heading', { name: 'Shortcuts', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  settings = await profileSettings(page, 'Shortcuts');
  await expect(toggle()).toBeChecked();
  await color().click();
  await expect(picker.getByRole('textbox', { name: 'Hex color' })).toHaveValue('#00ff00');
  await picker.getByRole('button', { name: 'Cancel' }).click();
  expect(await page.evaluate(() => window.__fakeCore!.sent.flatMap((msg) => (msg.type === 'cmd'
    && (msg.command.name === 'set_keydown_color_enabled' || msg.command.name === 'set_keydown_color') ? [msg.command] : []))))
    .toEqual([{ name: 'set_keydown_color_enabled', enabled: true }, { name: 'set_keydown_color', color: '#00ff00' }]);
});
