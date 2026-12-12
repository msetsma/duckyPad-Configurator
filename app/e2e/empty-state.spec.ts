import { expect, test } from '@playwright/test';

// F18 R8: the first run against the fake core. The empty stage offers its three ways in, keeps the core's hint
// after a Connect that found nothing, and opens a backup from the backups folder.
test('first run: Connect finds nothing and leaves its tips, then a backup opens from the backups folder', async ({ page }) => {
  await page.goto('/');
  const stage = page.getByRole('region', { name: 'No duckyPad loaded' });
  const button = (name: string) => stage.getByRole('button', { name, exact: true });
  await expect(button('Connect a duckyPad')).toBeEnabled();
  await expect(button('Open a profile folder')).toBeEnabled();
  await expect(button('Open a backup')).toBeEnabled();
  await expect(page.getByRole('note')).toHaveCount(0);

  await page.evaluate(() => {
    window.__fakeCore!.connectSetup = { devices: [], fwUpdate: 'unknown', driveTimeout: false, dumpFails: false };
  });
  await button('Connect a duckyPad').click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('duckyPad not found!');
  await question.getByRole('button', { name: 'Cancel' }).click();
  const hint = page.getByRole('note', { name: 'duckyPad not found!' });
  await expect(hint).toContainText('Try Another Cable');

  await button('Open a backup').click();
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await question.getByRole('button', { name: 'Use on Pro' }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  await expect(stage).toHaveCount(0);
  expect(await page.evaluate(() => window.__fakeCore!.pickedIn)).toEqual(['/appdata/profile_backups']);
});
