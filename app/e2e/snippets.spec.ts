import { expect, test } from '@playwright/test';
import { keyMenu, palette } from './helpers';

// F22e, F24 B2: the snippet library is a dialog that is not modal, opened from the key menu or Ctrl+K, so it stays
// open while another profile's key is picked. Ctrl+K also inserts a snippet by name.

test('save a key, rename it, insert across profiles, undo and remove the snippet', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const tab = (name: string) => page.getByRole('tab', { name, exact: true });
  await page.goto('/');
  await button('Open folder').click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(button('Open folder')).toBeEnabled();
  await button('Key 1, Copy').click();
  await keyMenu(page, 'Snippet library...');
  const library = page.getByRole('dialog', { name: 'Snippets' });
  await expect(library).toBeVisible();
  await page.getByRole('textbox', { name: 'Snippet name' }).fill('Selection');
  await button('Save snippet').click();
  await expect(page.getByRole('listitem', { name: 'Selection' })).toBeVisible();
  await button('Rename').click();
  await page.getByRole('textbox', { name: 'New snippet name' }).fill('Copy selection');
  await button('Apply').click();
  const row = page.getByRole('listitem', { name: 'Copy selection' });
  await expect(row).toBeVisible();
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);

  await tab('Media').click();
  await expect(button('Insert')).toBeDisabled();
  await button('Key 1, Play').click();
  await expect(page.getByText(/Insert replaces Play/)).toBeVisible();
  await button('Insert').click();
  await expect(button('Key 1, Copy')).toHaveAttribute('aria-pressed', 'true');
  await expect(button('Insert')).toBeEnabled();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(button('Key 1, Play')).toHaveAttribute('aria-pressed', 'true');
  await button('Insert').press('Enter');
  await expect(button('Key 1, Copy')).toHaveAttribute('aria-pressed', 'true');
  await expect(button('Insert')).toBeEnabled();
  await library.getByRole('button', { name: 'Close' }).click();
  await expect(library).toHaveCount(0);

  // Ctrl+K inserts it again, over the key the last insert made.
  await palette(page, 'insert snippet: copy', /^Insert snippet: Copy selection/);
  const script = page.getByRole('textbox', { name: 'On Press script' });
  await expect(script).toHaveText('CONTROL c');
  await button('Undo insert snippet').click();
  await expect(script).toHaveText('MK_PLAY');

  // Ctrl+K opens the library too.
  await palette(page, 'snippet library', /^Snippet library/);
  await expect(library).toBeVisible();
  await button('Remove').press('Enter');
  await expect(row.getByRole('button', { name: 'Cancel' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(button('Remove')).toBeFocused();
  await button('Remove').click();
  await button('Remove permanently').click();
  await expect(row).toHaveCount(0);
  await expect(button('Key 1, Play')).toHaveAttribute('aria-pressed', 'true');
});
