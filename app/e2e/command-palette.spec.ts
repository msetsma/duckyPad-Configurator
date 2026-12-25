import { expect, test, type Page } from '@playwright/test';

// F20: Ctrl+K finds a command, a profile and a key by name, all from the keyboard.
async function openFolder(page: Page) {
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  // The keys show before Open folder ends. Until it ends Ctrl+K opens no palette, and the typed space presses the
  // focused Open folder button, which opens the folder again.
  await expect(page.getByRole('button', { name: 'Open folder', exact: true })).toBeEnabled();
}

test('the command palette runs a command, shows a profile and selects a key of another profile', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  const palette = page.getByRole('dialog', { name: 'Command palette' });
  const search = palette.getByRole('combobox', { name: 'Find a command, profile or key' });

  await page.keyboard.press('ControlOrMeta+k');
  await expect(search).toBeFocused();
  await expect(palette.getByRole('option', { name: /^Save/ })).toHaveAttribute('aria-disabled', 'true');
  await page.keyboard.type('shortcuts');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: 'Keyboard shortcuts' })).toContainText('Find a command, profile or key');
  await page.keyboard.press('Escape');

  await openFolder(page);
  await page.getByRole('tab', { name: 'Media', exact: true }).click();
  await page.getByRole('tab', { name: 'Shortcuts', exact: true }).click();
  await expect(page.getByRole('tab', { name: 'Shortcuts', exact: true })).toHaveAttribute('aria-selected', 'true');

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('media');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Escape');
  await expect(palette).toHaveCount(0);

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('play');
  await expect(palette.getByRole('option', { name: /^Play/ })).toContainText('Media · Key 1');
  await page.keyboard.press('Enter');
  await expect(palette).toHaveCount(0);
  await expect(page.getByRole('tab', { name: 'Media', exact: true })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('button', { name: 'Key 1, Play' })).toHaveAttribute('aria-pressed', 'true');

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('shortcuts');
  await page.getByRole('option', { name: /^Shortcuts.*Profile 1/ }).click();
  await expect(page.getByRole('tab', { name: 'Shortcuts', exact: true })).toHaveAttribute('aria-selected', 'true');
});

test('the command palette runs a profile action through the dialog of its menu item', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const palette = page.getByRole('dialog', { name: 'Command palette' });

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('profile up');
  await expect(palette.getByRole('option', { name: /^Move profile up/ })).toHaveAttribute('aria-disabled', 'true');
  await page.keyboard.press('Escape');

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('rename');
  await page.keyboard.press('Enter');
  const rename = page.getByRole('dialog', { name: 'Rename profile' });
  await expect(rename.getByRole('textbox')).toHaveValue('Shortcuts');
  await rename.getByRole('textbox').fill('Work');
  await rename.getByRole('textbox').press('Enter');
  await expect(rename).toHaveCount(0);
  await expect(page.getByRole('tab', { name: 'Work', exact: true })).toHaveAttribute('aria-selected', 'true');

  await page.keyboard.press('ControlOrMeta+k');
  await page.keyboard.type('position');
  await page.keyboard.press('Enter');
  const move = page.getByRole('dialog', { name: 'Move to position' });
  await move.getByRole('textbox').fill('2');
  await move.getByRole('textbox').press('Enter');
  await expect(page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab').nth(1).locator('.name')).toHaveText('Work');
});
