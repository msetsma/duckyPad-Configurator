import { expect, test } from '@playwright/test';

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
  await page.getByLabel('Theme').selectOption('light');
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
  await expect(page.getByLabel('Theme')).toHaveValue('light');
});
