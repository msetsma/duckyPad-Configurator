import { expect, test } from '@playwright/test';

for (const pro of [true, false]) {
  test(`open a folder and browse ${pro ? 'Pro' : '2020'} profiles`, async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Open folder' }).click();
    const question = page.getByRole('alertdialog');
    await expect(question).toContainText('made from');
    await question.getByRole('button', { name: 'Open as Pro' }).click();
    await expect(question).toContainText('use this backup on');
    await question.getByRole('button', { name: pro ? 'Use on Pro' : 'Use on 2020' }).click();

    const keys = page.getByRole('list', { name: 'Keys', exact: true });
    await expect(keys.getByRole('listitem')).toHaveCount(pro ? 20 : 15);
    await expect(keys.getByRole('listitem').first()).toContainText('Copy');
    await expect(page.getByRole('list', { name: 'Encoders' })).toHaveCount(pro ? 1 : 0);
    if (pro) {
      await page.getByRole('button', { name: 'Next module' }).click();
      await expect(page.getByRole('heading', { name: 'Expansion module 2' })).toBeVisible();
    }
    await page.getByRole('tab', { name: 'Shortcuts' }).press('ArrowDown');
    await expect(page.getByRole('tab', { name: 'Media' })).toHaveAttribute('aria-selected', 'true');
    await expect(keys.getByRole('listitem').first()).toContainText('Play');
    if (pro) await expect(page.getByRole('heading', { name: 'Expansion module 1' })).toBeVisible();
    await page.getByRole('tab', { name: 'Media' }).press('ArrowUp');
    await expect(keys.getByRole('listitem').first()).toContainText('Copy');
    await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled();
  });
}

test('frame: handshake, theme, busy overlay and an error, against the fake backend', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  const status = page.getByTestId('status');
  await expect(status).toContainText('Not connected');
  await expect(page).toHaveTitle(/^duckyPad Configurator v5\./);

  // Theme: system follows the browser, the choice overrides it.
  const html = page.locator('html');
  await expect(html).toHaveAttribute('data-theme', 'light');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Settings...' }).click();
  await page.getByLabel('Theme').selectOption('light');
  await page.keyboard.press('Escape');
  await expect(html).toHaveAttribute('data-theme', 'light');

  // The busy overlay follows state.operation and the frame turns inert.
  await page.evaluate(() => window.__fakeCore!.startOperation('save'));
  await expect(page.getByTestId('busy-overlay')).toBeVisible();
  await expect(status).toContainText('Saving...');
  await expect(page.locator('.work')).toHaveAttribute('inert', '');

  // An error shows above the overlay and can be dismissed while it is up.
  await page.evaluate(() => window.__fakeCore!.error('internal', 'boom'));
  const alert = page.getByRole('alert');
  await expect(alert).toContainText('boom');
  await alert.getByRole('button', { name: /Dismiss/ }).click();
  await expect(alert).toHaveCount(0);

  await page.evaluate(() => window.__fakeCore!.endOperation());
  await expect(page.getByTestId('busy-overlay')).toHaveCount(0);
  await expect(status).toContainText('Not connected');

  // A reload asks for the state again and keeps the theme choice.
  await page.reload();
  await expect(status).toContainText('Not connected');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.getByRole('button', { name: 'More', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Settings...' }).click();
  await expect(page.getByLabel('Theme')).toHaveValue('light');
});
