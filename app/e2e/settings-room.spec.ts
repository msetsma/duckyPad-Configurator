import { expect, test } from '@playwright/test';
import { palette, room, sent } from './helpers';

// F18 R12, the audit's §3.3 flow 6, F24 B3: the app's own settings, the help and the app update, in the Settings room
// of the rail (it was the Settings dialog of the More menu). The command palette runs each of them too.

test('Settings: the backups to keep reach the core, a bad count is refused, and the zoom steps and resets', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await room(page, 'Settings');
  const settings = page.getByRole('main', { name: 'Settings' });
  await expect(page.getByRole('navigation', { name: 'Rooms' }).getByRole('button', { name: 'Settings' }))
    .toHaveAttribute('aria-current', 'page');
  const keep = settings.getByRole('textbox', { name: 'Backups to keep' });
  await expect(keep).toHaveValue('20');
  await keep.fill('abc');
  await expect(settings).toContainText('Enter a whole number from 1 to 9999.');
  await keep.fill('5');
  await keep.press('Enter');
  await expect.poll(() => sent(page, 'set_backup_keep')).toEqual([{ name: 'set_backup_keep', keep: 5 }]);

  const zoom = settings.getByRole('status', { name: 'Zoom' });
  await expect(zoom).toHaveText('100 %');
  await settings.getByRole('button', { name: 'Zoom in' }).click();
  await expect(zoom).toHaveText('110 %');
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.zoom)).toBe(1.1);
  await settings.getByRole('button', { name: 'Default' }).click();
  await expect(zoom).toHaveText('100 %');

  await room(page, 'Edit profiles');
  await expect(settings).toHaveCount(0);
  await palette(page, 'settings', /^Settings/);
  await expect(settings.getByRole('textbox', { name: 'Backups to keep' })).toHaveValue('5');
});

test('an app update is offered in Settings; a failed install says why, a second one installs the release', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await page.evaluate(() => {
    window.__fakeCore!.updateError = 'network down';
    window.__fakeCore!.publish({ app_update: { text: 'Update to v5.9.0', update_available: true, tag: 'v5.9.0' } });
  });
  // The rail marks the room that has news.
  const rail = page.getByRole('navigation', { name: 'Rooms' });
  await expect(rail.getByRole('button', { name: 'Settings (update available)' })).toBeVisible();
  await expect(rail.getByRole('button', { name: 'Device', exact: true })).toBeVisible();
  await room(page, 'Settings');
  const offer = page.getByRole('alertdialog', { name: 'Update available' });
  await page.getByRole('main', { name: 'Settings' }).getByRole('button', { name: 'Update to v5.9.0' }).click();
  await expect(offer).toContainText('duckyPad Configurator v5.9.0 is available.');
  await offer.getByRole('button', { name: 'Install and restart' }).click();
  await expect(offer).toContainText('The update could not be installed: network down');
  await offer.getByRole('button', { name: 'Close' }).click();
  await expect(offer).toHaveCount(0);

  // The palette offers it as well.
  await page.evaluate(() => { window.__fakeCore!.updateError = null; });
  await palette(page, 'update to', /^Update to v5\.9\.0/);
  await expect(offer).toContainText('duckyPad Configurator v5.9.0 is available.');
  await offer.getByRole('button', { name: 'Install and restart' }).click();
  await expect(offer).toHaveCount(0);
  expect(await page.evaluate(() => window.__fakeCore!.installed)).toEqual(['v5.9.0']);
});

test('the look, the shortcut sheet and the help in Settings; Ctrl+K opens the palette, not Connect (F18 R10, F20)', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await room(page, 'Settings');
  const settings = page.getByRole('main', { name: 'Settings' });
  await expect(settings.getByRole('radiogroup', { name: 'Theme' })).toBeVisible();
  await expect(settings.getByRole('radiogroup', { name: 'Light or dark' })).toBeVisible();
  await expect(settings).not.toContainText('DUCKYPAD_');

  const sheet = page.getByRole('dialog', { name: 'Keyboard shortcuts' });
  await settings.getByRole('button', { name: 'Keyboard shortcuts' }).click();
  await expect(sheet).toContainText('Ctrl+Shift+K');
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await page.keyboard.press('Shift+Slash');
  await expect(sheet).toContainText('Find a command, profile or key');
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);

  await settings.getByRole('button', { name: 'User Manual' }).click();
  await settings.getByRole('button', { name: 'Open logs folder' }).click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.opened)).toEqual(['link:user_manual', 'folder:logs']);
  await expect(settings.getByRole('button', { name: 'Open logs folder' })).toBeEnabled(); // its reply came

  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.keyboard.press('Control+Shift+K');
  await expect.poll(async () => (await sent(page, 'connect')).length).toBe(1);
});
