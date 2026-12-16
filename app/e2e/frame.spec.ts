import { expect, test } from '@playwright/test';
import { profileTab, room } from './helpers';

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
    await expect(page.getByRole('list', { name: /^Knob \d actions$/ })).toHaveCount(pro ? 2 : 0);
    if (pro) {
      await page.getByRole('button', { name: 'Next module' }).click();
      await expect(page.getByRole('heading', { name: 'Expansion module 2' })).toBeVisible();
    }
    await profileTab(page, 'Shortcuts').press('ArrowDown');
    await expect(profileTab(page, 'Media')).toHaveAttribute('aria-selected', 'true');
    await expect(keys.getByRole('listitem').first()).toContainText('Play');
    if (pro) await expect(page.getByRole('heading', { name: 'Expansion module 1' })).toBeVisible();
    await profileTab(page, 'Media').press('ArrowUp');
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

  // Look (F24 B1, B3): Catppuccin in dark by default, whatever the browser says; Auto follows the browser, Light and
  // Dark override it; a theme with no light version stays dark.
  const html = page.locator('html');
  await expect(html).toHaveAttribute('data-palette', 'catppuccin');
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await room(page, 'Settings');
  const theme = page.getByRole('radiogroup', { name: 'Theme' });
  const scheme = page.getByRole('radiogroup', { name: 'Light or dark' });
  await expect(theme.getByRole('radio', { name: 'Catppuccin' })).toBeChecked();
  await expect(scheme.getByRole('radio', { name: 'Dark' })).toBeChecked();
  await scheme.getByRole('radio', { name: 'Auto' }).click();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await scheme.getByRole('radio', { name: 'Light' }).click();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await theme.getByRole('radio', { name: 'Nord (dark only)' }).click();
  await expect(html).toHaveAttribute('data-palette', 'nord');
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await theme.getByRole('radio', { name: 'Gruvbox' }).click();
  await expect(html).toHaveAttribute('data-palette', 'gruvbox');
  await expect(html).toHaveAttribute('data-theme', 'light');
  await room(page, 'Edit profiles');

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
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(html).toHaveAttribute('data-palette', 'gruvbox');
  await room(page, 'Settings');
  await expect(theme.getByRole('radio', { name: 'Gruvbox' })).toBeChecked();
  await expect(scheme.getByRole('radio', { name: 'Light' })).toBeChecked();
});
