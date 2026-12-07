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
  for (let i = 0; i < 2; i++) await question.getByRole('button', { name: 'Yes' }).click();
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
