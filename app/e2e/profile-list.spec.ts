import { expect, test } from '@playwright/test';
import { scriptCheck } from './helpers';

// F18 R6, F24 B2: a 30-profile list with search, counts and the profile menu on a right-click. The open profile's keys
// are on the pad under the list.
test('find, open and act on profiles in a 30-profile list', async ({ page }) => {
  await page.goto('/');
  await page.evaluate(() => { window.__fakeCore!.profileCount = 30; });
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: 'Use on Pro' }).click();

  const list = page.getByRole('tablist', { name: 'Profiles' });
  const tab = (name: string) => list.getByRole('tab', { name, exact: true });
  await expect(list.getByRole('tab')).toHaveCount(30);
  await expect(page.getByText('30 profiles (max 63)')).toBeVisible();

  // End selects the last row, which scrolls into view.
  await tab('Shortcuts').focus();
  await page.keyboard.press('End');
  await expect(tab('Notion')).toHaveAttribute('aria-selected', 'true');
  await expect(tab('Notion')).toBeInViewport();

  const filter = page.getByRole('searchbox', { name: 'Filter profiles' });
  await filter.fill('disc');
  // The selected profile stays in view under a filter (B203).
  await expect(list.getByRole('tab').locator('.name')).toHaveText(['Discord', 'Notion']);
  await tab('Discord').click();
  await expect(tab('Discord')).toHaveAccessibleDescription(/1 problem: Save stops on them/);
  await page.getByRole('button', { name: /^Key 1, Copy/ }).click();
  await expect(page.getByRole('button', { name: /^Key 1, Copy/ })).toHaveAttribute('aria-pressed', 'true');
  // Its script's check shows the problem.
  await expect(scriptCheck(page)).toHaveAttribute('data-error', '');
  // The tablist holds only tabs.
  await expect(list.getByRole('list')).toHaveCount(0);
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
  await expect(page.getByText('31 profiles (max 63)')).toBeVisible();

  // A duplicate under a filter it does not match is still shown, selected (B203).
  await filter.fill('discord');
  await tab('Zoom 2').click({ button: 'right' });
  await page.getByRole('menuitem', { name: 'Duplicate', exact: true }).click();
  await page.getByRole('dialog').getByRole('textbox').fill('Work');
  await page.getByRole('dialog').getByRole('textbox').press('Enter');
  await expect(tab('Work')).toHaveAttribute('aria-selected', 'true');
  await expect(list.getByRole('tab').locator('.name')).toHaveText(['Work', 'Discord']);
});
