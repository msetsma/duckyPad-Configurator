import { expect, test } from '@playwright/test';

test('save a key, rename it, insert across profiles, undo and remove the snippet', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const tab = (name: string) => page.getByRole('tab', { name, exact: true });
  await page.goto('/');
  await button('Open folder').click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(button('Open folder')).toBeEnabled();
  await button('Key 1, Copy').click();
  await tab('Snippets').click();
  await page.getByRole('textbox', { name: 'Snippet name' }).fill('Selection');
  await button('Save snippet').click();
  await expect(page.getByRole('listitem', { name: 'Selection' })).toBeVisible();
  await button('Rename').click();
  await page.getByRole('textbox', { name: 'New snippet name' }).fill('Copy selection');
  await button('Apply').click();
  const row = page.getByRole('listitem', { name: 'Copy selection' });
  await expect(row).toBeVisible();
  await expect(page.getByText('Unsaved', { exact: true })).toHaveCount(0);

  await tab('Media').click();
  await expect(button('Insert')).toBeDisabled();
  await button('Key 1, Play').click();
  await expect(page.getByText(/Insert replaces Play/)).toBeVisible();
  await button('Insert').click();
  await expect(button('Key 1, Copy')).toHaveAttribute('aria-pressed', 'true');
  await tab('Script').click();
  const script = page.getByRole('textbox', { name: 'On Press script' });
  await expect(script).toHaveText('CONTROL c');
  await button('Undo paste').click();
  await expect(script).toHaveText('MK_PLAY');
  await tab('Snippets').click();
  await button('Remove').click();
  await button('Remove permanently').click();
  await expect(row).toHaveCount(0);
  await expect(button('Key 1, Play')).toHaveAttribute('aria-pressed', 'true');
});
