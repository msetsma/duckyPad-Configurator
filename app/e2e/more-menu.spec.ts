import { expect, test } from '@playwright/test';

test('import, export, backups, the stdlib fetch and a link from the More menu', async ({ page }) => {
  await page.goto('/');
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const question = page.getByRole('alertdialog');
  const item = async (name: string) => {
    await button('More').click();
    await page.getByRole('menuitem', { name, exact: true }).click();
  };
  const opened = () => page.evaluate(() => window.__fakeCore?.opened ?? []);

  await item('Discord Chatroom');
  await item('Backups');
  await expect(question).toContainText('All your backups are here!');
  await question.getByRole('button', { name: 'OK' }).click();
  await item('Fetch latest standard library');
  await expect(question).toContainText('Fetch result: SUCCESS');
  await question.getByRole('button', { name: 'Yes' }).click();
  await expect.poll(opened).toEqual(['link:discord', 'folder:backups', 'folder:stdlib']);

  await button('Open folder').click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await item('Import profile...');
  await expect(question).toContainText('Select a duckyPad_Profile.zip file');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(page.getByRole('tab', { name: 'Imported', exact: true })).toHaveAttribute('aria-selected', 'true');

  await item('Export profiles...');
  const picker = page.getByRole('dialog', { name: 'Select-a-Profile' });
  await picker.getByRole('checkbox', { name: 'Imported' }).click();
  await picker.getByRole('button', { name: 'Select', exact: true }).click();
  await expect(question).toContainText('Export Complete!');
  await question.getByRole('button', { name: 'No' }).click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore?.exported ?? []))
    .toEqual(['/example/profiles/duckyPad_Profile_Imported.zip']);
});

test('Settings and the shortcut sheet from the app menu; Ctrl+K opens the palette, not Connect (F18 R10, F20)', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Settings...' }).click();
  const settings = page.getByRole('dialog', { name: 'Settings' });
  await expect(settings.getByLabel('Theme')).toBeVisible();
  await expect(settings).not.toContainText('DUCKYPAD_');
  await settings.getByRole('button', { name: 'Close' }).click();
  await expect(settings).toHaveCount(0);

  await page.keyboard.press('Shift+Slash');
  const sheet = page.getByRole('dialog', { name: 'Keyboard shortcuts' });
  await expect(sheet).toContainText('Ctrl+Shift+K');
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);

  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.keyboard.press('Control+Shift+K');
  await expect.poll(() => page.evaluate(() => (window.__fakeCore?.sent ?? [])
    .filter((m) => m.type === 'cmd' && m.command.name === 'connect').length)).toBe(1);
});