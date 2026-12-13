import { expect, test } from '@playwright/test';

test('save a local folder: every question answered in the page, then "Done!"', async ({ page }) => {
  await page.goto('/');
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const question = page.getByRole('alertdialog');
  const status = page.getByTestId('status');
  const badge = page.getByText('Unsaved', { exact: true });

  await expect(status).toContainText('Not connected');
  await expect(button('Save')).toBeDisabled();
  await button('Open folder').click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(button('Save')).toBeEnabled();

  // Remove a profile, so Save asks before deleting its folder.
  await page.getByRole('tab', { name: 'Media' }).click();
  await button('Profile actions').click();
  await page.getByRole('menuitem', { name: 'Remove' }).click();
  await question.getByRole('button', { name: 'Remove profile' }).click();
  await expect(badge).toBeVisible();
  await page.evaluate(() => {
    window.__fakeCore!.saveSetup = { skipped: ['profile_Old (not in profile_info.txt)'], staleKeyFiles: ['profile_Shortcuts/key3.dsb'], failSync: false };
  });

  await page.keyboard.press('Control+s');
  await expect(question).toContainText('Some files were not loaded');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(question).toContainText('Save will delete this profile from the folder:');
  await expect(question.getByRole('button', { name: 'Cancel save' })).toBeFocused();
  await question.getByRole('button', { name: 'Delete 1 profile' }).click();
  await expect(question).toContainText('profile_Shortcuts/key3.dsb');
  // F18 R9: the bar shows the steps, the backup running.
  const steps = page.getByRole('list', { name: 'Save steps' });
  await expect(steps.getByRole('listitem')).toHaveText(['Compile', 'Backup', 'Write']);
  await expect(steps.locator('[aria-current="step"]')).toHaveText('Backup');
  await page.keyboard.press('Enter'); // the focus is on No: keep the old key files
  // F21: last, the preview of what Save writes; Removed shows the profile again.
  await expect(question.getByRole('region', { name: 'Removed profiles' })).toHaveText(/Media/);
  await question.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(status).toContainText('Done!');
  await expect(status).toContainText('Removed Media.');
  await expect(steps).toHaveCount(0);
  await expect(badge).toHaveCount(0);
  await expect(question).toHaveCount(0);
});

test('the unsaved mark sits inside the status bar, beside Save', async ({ page }) => {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder' }).click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await page.evaluate(() => window.__fakeCore!.publish({ unsaved: true }));
  const mark = await page.getByText('Unsaved', { exact: true }).boundingBox();
  const bar = await page.locator('.statusbar').boundingBox();
  expect(mark && bar).toBeTruthy();
  expect(mark!.y).toBeGreaterThanOrEqual(bar!.y);
  expect(mark!.y + mark!.height).toBeLessThanOrEqual(bar!.y + bar!.height);
});

test('a sync that fails part way says to Save again, until a Save ends well', async ({ page }) => {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  const status = page.getByTestId('status');
  const save = page.getByRole('button', { name: 'Save', exact: true });

  await page.getByRole('button', { name: 'Open folder' }).click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await page.evaluate(() => {
    window.__fakeCore!.saveSetup = { skipped: [], staleKeyFiles: [], failSync: true };
  });
  await save.click();
  await question.getByRole('button', { name: 'Save', exact: true }).click(); // the preview (F21)
  await expect(question).toContainText('No space left on device');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(status).toContainText('Save did not finish');
  await expect(status).toContainText('The folder may hold old and new files. Save again.');
  await expect(page.getByText('Unsaved', { exact: true })).toBeVisible();

  await page.evaluate(() => {
    window.__fakeCore!.saveSetup = { skipped: [], staleKeyFiles: [], failSync: false };
  });
  await save.click();
  await question.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(status).toContainText('Done!');
  await expect(page.getByText('Unsaved', { exact: true })).toHaveCount(0);
});
