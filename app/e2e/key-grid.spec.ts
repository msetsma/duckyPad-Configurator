import { expect, test } from '@playwright/test';

test('select, drag to swap, carry with the keyboard and rotate on a Pro', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const text of ['made from', 'use this folder']) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name: 'Yes' }).click();
  }

  const copy = page.getByRole('button', { name: 'Key 1, Copy' });
  await copy.click();
  await expect(copy).toHaveAttribute('aria-pressed', 'true');

  // A real pointer drag: the drop target comes from elementFromPoint, not the event target.
  await copy.dragTo(page.getByRole('button', { name: 'Key 6, empty' }));
  const moved = page.getByRole('button', { name: 'Key 6, Copy' });
  await expect(moved).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText('Unsaved')).toBeVisible();

  // Keyboard: M carries the key, an arrow picks the slot, Enter drops it there.
  await moved.focus();
  await page.keyboard.press('m');
  await expect(page.getByText(/^Moving Key 6/)).toBeVisible();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Key 7, Copy' })).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Control+z');
  await expect(page.getByRole('button', { name: 'Key 6, Copy' })).toHaveAttribute('aria-pressed', 'true');

  await page.getByRole('button', { name: /Rotate/ }).click();
  await expect(page.getByRole('button', { name: /Rotate/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('list', { name: 'Keys', exact: true }).getByRole('button').first()).toHaveAccessibleName('Key 4, empty');
});
