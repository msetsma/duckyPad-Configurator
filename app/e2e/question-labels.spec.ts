import { expect, test } from '@playwright/test';

// F18 R7: the core names each question's buttons; the page shows them and answers with the button's value.
test('a labelled question answers with the button that says what it does', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await page.evaluate(() => {
    void window.__fakeCore!.ask({
      kind: 'askyesno_warning', title: 'Delete profiles?', message: 'Save will delete these 3 profiles from the folder.',
      buttons: { yes: 'Delete 3 profiles', no: 'Cancel save', danger: true },
    }).then((answer) => { (window as unknown as { answer: unknown }).answer = answer; });
  });
  const question = page.getByRole('alertdialog');
  await expect(question.getByRole('button')).toHaveText(['Cancel save', 'Delete 3 profiles']);
  await expect(question.getByRole('button', { name: 'Cancel save' })).toBeFocused();
  await expect(question.getByRole('button', { name: 'Delete 3 profiles' })).toHaveClass(/danger/);
  await question.getByRole('button', { name: 'Delete 3 profiles' }).click();
  await expect(question).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { answer: unknown }).answer)).toBe(true);
});
