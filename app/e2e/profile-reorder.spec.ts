import { expect, test, type Page } from '@playwright/test';

async function openWithThree(page: Page) {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: 'Use on Pro' }).click();
  await page.getByRole('tab', { name: 'Media', exact: true }).click();
  await page.getByRole('button', { name: 'New profile', exact: true }).click();
  await page.getByRole('dialog').getByRole('textbox').fill('Games');
  await page.getByRole('dialog').getByRole('textbox').press('Enter');
  await expect(page.getByRole('tab', { name: 'Games', exact: true })).toHaveAttribute('aria-selected', 'true');
}

// A row shows the key count and marks too: its name is in `.name`.
const names = (page: Page) => page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab').locator('.name');

test('reorder profiles by drag, keyboard and position', async ({ page }) => {
  await openWithThree(page);
  const tab = (name: string) => page.getByRole('tab', { name, exact: true });

  // Drag Shortcuts past Games: one move, and the moved profile is selected, not the tab under the drop.
  const from = await tab('Shortcuts').boundingBox();
  const to = await tab('Games').boundingBox();
  if (!from || !to) throw new Error('tabs are not laid out');
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 8 });
  await expect(tab('Games')).toHaveAttribute('data-drop', 'after');
  // While dragged, the tab follows the pointer and the tabs it passes slide out of the way (owner 21, 50).
  await expect(page.getByRole('tablist', { name: 'Profiles' })).toHaveAttribute('data-reordering', 'dragging');
  await expect(tab('Shortcuts')).toHaveCSS('transform', /matrix/);
  await expect(tab('Games')).toHaveCSS('transform', /matrix/);
  await page.mouse.up();
  await expect(names(page)).toHaveText(['Media', 'Games', 'Shortcuts']);
  await expect(tab('Shortcuts')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('heading', { name: 'Shortcuts', exact: true })).toBeVisible();

  // Alt+Up moves the focused tab and keeps the focus on it.
  await tab('Shortcuts').focus();
  await page.keyboard.press('Alt+ArrowLeft'); // the list is vertical: no move, and the webview does not go back
  await page.keyboard.press('Alt+ArrowUp');
  await expect(names(page)).toHaveText(['Media', 'Shortcuts', 'Games']);
  await expect(tab('Shortcuts')).toBeFocused();
  await expect(page).toHaveURL(/\/$/);

  await page.getByRole('button', { name: 'Profile actions', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Move to position...', exact: true }).click();
  await page.getByRole('dialog').getByRole('textbox').fill('1');
  await page.getByRole('dialog').getByRole('textbox').press('Enter');
  await expect(names(page)).toHaveText(['Shortcuts', 'Media', 'Games']);
  await expect(tab('Shortcuts')).toHaveAttribute('aria-selected', 'true');

  // Removing the last row selects the row before it.
  await tab('Games').click();
  await page.getByRole('button', { name: 'Profile actions', exact: true }).click();
  await page.getByRole('menuitem', { name: 'Remove', exact: true }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Remove profile' }).click();
  await expect(names(page)).toHaveText(['Shortcuts', 'Media']);
  await expect(tab('Media')).toHaveAttribute('aria-selected', 'true');
});
