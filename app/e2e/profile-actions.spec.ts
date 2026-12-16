import { expect, test } from '@playwright/test';

test('edit profile names, order and membership in a local session', async ({ page }) => {
  await page.goto('/');
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const tab = (name: string) => page.getByRole('tab', { name, exact: true });
  // A row shows the key count and marks too: its name is in `.name`.
  const names = page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab').locator('.name');
  const question = page.getByRole('alertdialog');
  const dialog = page.getByRole('dialog');
  const nameInput = dialog.getByRole('textbox');
  const action = async (name: string) => {
    await button('Profile actions').click();
    await page.getByRole('menuitem', { name, exact: true }).click();
  };
  await button('Open folder').click();
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: 'Use on Pro' }).click();

  await action('Duplicate');
  await expect(nameInput).toHaveValue('Shortcuts');
  await expect(dialog).toContainText('taken by profile 1');
  await expect(dialog.getByRole('button', { name: 'Duplicate profile' })).toBeDisabled();
  await nameInput.fill('  Café/  Mode. ');
  await expect(dialog).toContainText('Will be saved as Caf Mode (8/15 bytes)');
  await nameInput.press('Enter');
  await expect(tab('Caf Mode')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toContainText('Copy');

  await action('Rename');
  await nameInput.fill('CAF MODE');
  await nameInput.press('Enter');
  await expect(tab('CAF MODE')).toHaveAttribute('aria-selected', 'true');
  await action('Move up');
  await expect(names.first()).toHaveText('CAF MODE');
  await action('Move down');
  await expect(names.nth(1)).toHaveText('CAF MODE');

  await action('Remove');
  await expect(question).toContainText('Remove profile "CAF MODE" and all its keys?');
  await expect(question.getByRole('button', { name: 'Cancel' })).toBeFocused();
  await question.getByRole('button', { name: 'Cancel' }).click();
  await expect(tab('CAF MODE')).toHaveAttribute('aria-selected', 'true');
  await action('Remove');
  await question.getByRole('button', { name: 'Remove profile' }).click();
  await expect(tab('CAF MODE')).toHaveCount(0);
  await expect(tab('Media')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);

  await button('New profile').click();
  await nameInput.fill('🐥?');
  await expect(dialog.getByRole('button', { name: 'New profile' })).toBeDisabled();
  await nameInput.press('Escape');
  await expect(dialog).toHaveCount(0);
  await button('New profile').click();
  await nameInput.fill('abcdefghijklmnop');
  await nameInput.press('Enter');
  await expect(tab('abcdefghijklmno')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).not.toContainText('Play');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
  await button('Open folder').click();
  await expect(question).toContainText('Connect without saving?');
  await question.getByRole('button', { name: 'No' }).click();
  await expect(tab('abcdefghijklmno')).toHaveAttribute('aria-selected', 'true');
});
