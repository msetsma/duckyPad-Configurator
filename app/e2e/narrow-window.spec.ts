import { expect, type Page, test } from '@playwright/test';

// B183: a tiling window manager can make the window narrower than its minimum width.
// Open folder, Connect and Save must stay inside the viewport at any width, also with a wide Pro profile loaded.
async function expectActionsOnScreen(page: Page) {
  for (const name of ['Open folder', 'Connect', 'Save']) {
    await expect(page.getByRole('button', { name, exact: true })).toBeInViewport({ ratio: 1 });
  }
}

for (const width of [600, 700, 900]) {
  test(`bottom bar actions stay on screen at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 600 });
    await page.goto('/');
    await expect(page.getByTestId('status')).toContainText('Not connected');
    await expectActionsOnScreen(page);

    await page.getByRole('button', { name: 'Open folder' }).click();
    const question = page.getByRole('alertdialog');
    await question.getByRole('button', { name: 'Open as Pro' }).click();
    await expect(question).toContainText('use this backup on');
    await question.getByRole('button', { name: 'Use on Pro' }).click();
    await expect(page.getByRole('list', { name: 'Keys', exact: true }).getByRole('listitem')).toHaveCount(20);
    await expectActionsOnScreen(page);
    // The rooms rail keeps every room on screen.
    for (const name of ['Edit profiles', 'Device', 'Settings'])
      await expect(page.getByRole('navigation', { name: 'Rooms' }).getByRole('button', { name })).toBeInViewport({ ratio: 1 });
  });
}
