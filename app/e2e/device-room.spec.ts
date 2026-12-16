import { expect, test } from '@playwright/test';
import { palette, profileTab, room, sent } from './helpers';

// F24 B3: the Device room holds what the More menu had for the pads: import and export, the backups, Connect and Open
// folder, the firmware. The stdlib fetch is in the user header's tab and the palette; the links are in Settings.
test('import, export, backups, the stdlib fetch and a link from the rooms and the palette', async ({ page }) => {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  const device = page.getByRole('main', { name: 'Device' });
  const opened = () => page.evaluate(() => window.__fakeCore?.opened ?? []);
  await expect(page.getByTestId('status')).toContainText('Not connected');

  await room(page, 'Settings');
  await page.getByRole('main', { name: 'Settings' }).getByRole('button', { name: 'Discord Chatroom' }).click();
  await room(page, 'Device');
  await expect(device.getByRole('button', { name: 'Import profile...' })).toBeDisabled(); // nothing is open
  await device.getByRole('button', { name: 'Open backups folder' }).click();
  await expect(question).toContainText('All your backups are here!');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(device.getByRole('button', { name: 'Open backups folder' })).toBeEnabled(); // its reply came
  await palette(page, 'fetch latest', /^Fetch latest standard library/);
  await expect(question).toContainText('Fetch result: SUCCESS');
  await question.getByRole('button', { name: 'Yes' }).click();
  await expect.poll(opened).toEqual(['link:discord', 'folder:backups', 'folder:stdlib']);

  // The room's own Open folder.
  await device.getByRole('button', { name: 'Open folder', exact: true }).click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(page.getByTestId('status')).toContainText('Local folder (duckyPad Pro)');
  await device.getByRole('button', { name: 'Import profile...' }).click();
  await expect(question).toContainText('Select a duckyPad_Profile.zip file');
  await question.getByRole('button', { name: 'OK' }).click();
  await room(page, 'Edit profiles');
  await expect(profileTab(page, 'Imported')).toHaveAttribute('aria-selected', 'true');

  await palette(page, 'export', /^Export profiles\.\.\./);
  const picker = page.getByRole('dialog', { name: 'Select-a-Profile' });
  await picker.getByRole('checkbox', { name: 'Imported' }).click();
  await picker.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(question).toContainText('Export Complete!');
  await question.getByRole('button', { name: 'No' }).click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore?.exported ?? []))
    .toEqual(['/example/profiles/duckyPad_Profile_Imported.zip']);

  await room(page, 'Device');
  await device.getByRole('button', { name: 'Export profiles...' }).click();
  await expect(picker).toBeVisible();
  await picker.getByRole('button', { name: 'Cancel' }).click();
  await expect(picker).toHaveCount(0);
});

test('the firmware buttons are in the Device room, and the rail marks it while an update waits', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  const rail = page.getByRole('navigation', { name: 'Rooms' });
  await page.evaluate(() => window.__fakeCore!.publish({
    fw_update: { text: 'Firmware (3.1.0): Update available! Click me!', update_available: true },
  }));
  await expect(rail.getByRole('button', { name: 'Device (update available)' })).toBeVisible();
  await room(page, 'Device');
  const device = page.getByRole('main', { name: 'Device' });
  await expect(device.getByRole('heading', { name: 'Firmware' })).toBeVisible();
  await device.getByRole('button', { name: 'Firmware page' }).click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.opened)).toEqual(['link:firmware_update']);
  await expect(device.getByRole('button', { name: 'Update firmware' })).toBeEnabled();
  await device.getByRole('button', { name: 'Update firmware' }).click();
  await expect.poll(() => sent(page, 'flash_firmware')).toEqual([{ name: 'flash_firmware', source: 'latest' }]);
});
