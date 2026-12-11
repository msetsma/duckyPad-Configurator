import { expect, test } from '@playwright/test';

// F18 R6: a 30-profile list with search, counts, the open profile's keys and the profile menu on a right-click.
test('find, open and act on profiles in a 30-profile list', async ({ page }) => {
  await page.goto('/');
  await page.evaluate(() => { window.__fakeCore!.profileCount = 30; });
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  await question.getByRole('button', { name: 'Yes' }).click();
  await expect(question).toContainText('use this folder');
  await question.getByRole('button', { name: 'Yes' }).click();

  const list = page.getByRole('tablist', { name: 'Profiles' });
  const tab = (name: string) => list.getByRole('tab', { name, exact: true });
  await expect(list.getByRole('tab')).toHaveCount(30);
  await expect(page.getByText('30 of 63')).toBeVisible();

  // End selects the last row, which scrolls into view.
  await tab('Shortcuts').focus();
  await page.keyboard.press('End');
  await expect(tab('Notion')).toHaveAttribute('aria-selected', 'true');
  await expect(tab('Notion')).toBeInViewport();

  const filter = page.getByRole('searchbox', { name: 'Filter profiles' });
  await filter.fill('disc');
  await expect(list.getByRole('tab')).toHaveText(['Discord']);
  await tab('Discord').click();
  await expect(tab('Discord')).toHaveAccessibleDescription(/1 problem: Save stops on them/);
  const keys = page.getByRole('list', { name: 'Keys of Discord' });
  await keys.getByRole('button', { name: 'Copy, Key 1, 1 problem' }).click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await filter.press('Escape');
  await expect(list.getByRole('tab')).toHaveCount(30);

  // Up and Down move along the list; a right-click opens the profile menu for the row it selects.
  await tab('Discord').focus();
  await page.keyboard.press('ArrowDown');
  await expect(tab('VS Code')).toHaveAttribute('aria-selected', 'true');
  await tab('Zoom').click({ button: 'right' });
  await expect(tab('Zoom')).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('menuitem', { name: 'Duplicate', exact: true }).click();
  await page.getByRole('dialog').getByRole('textbox').fill('Zoom 2');
  await page.getByRole('dialog').getByRole('textbox').press('Enter');
  await expect(tab('Zoom 2')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByText('31 of 63')).toBeVisible();
});
