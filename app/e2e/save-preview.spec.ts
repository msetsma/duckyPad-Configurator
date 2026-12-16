import { expect, type Page, test } from '@playwright/test';

// F21: before Save writes, the page lists the profiles it adds, changes and removes. Cancel writes nothing and keeps
// the edits; Save writes. Show Save preview in Settings turns it off, and the choice survives a reload.

async function openFolder(page: Page): Promise<void> {
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled();
}

async function profileAction(page: Page, name: string): Promise<void> {
  await page.getByRole('button', { name: 'Profile actions', exact: true }).click();
  await page.getByRole('menuitem', { name, exact: true }).click();
}

test('a renamed and a removed profile show before anything is written; Cancel keeps the edits, Save writes', async ({ page }) => {
  await page.goto('/');
  const status = page.getByTestId('status');
  const question = page.getByRole('alertdialog');
  const preview = page.getByRole('alertdialog', { name: 'Save these changes?' });
  const unsaved = page.getByText('Unsaved', { exact: true });
  await openFolder(page);

  await profileAction(page, 'Rename');
  const name = page.getByRole('dialog').getByRole('textbox');
  await name.fill('Work');
  await name.press('Enter');
  await page.getByRole('tab', { name: 'Media', exact: true }).click();
  await profileAction(page, 'Remove');
  await question.getByRole('button', { name: 'Remove profile' }).click();
  await expect(unsaved).toBeVisible();

  // The delete question comes first, as before the preview (owner decision 1).
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(question).toContainText('Save will delete these 2 profiles from the folder:');
  await question.getByRole('button', { name: 'Delete 2 profiles' }).click();
  await expect(preview.getByRole('region', { name: 'Added profiles' })).toHaveText(/Work/);
  await expect(preview.getByRole('region', { name: 'Removed profiles' }).getByRole('listitem')).toHaveText(['Media', 'Shortcuts']);
  await expect(preview.getByRole('region', { name: 'Changed profiles' })).toHaveCount(0);
  await expect(preview).toContainText('Files outside profile folders will change.');
  await expect(preview.getByRole('button', { name: 'Cancel' })).toBeFocused();
  await expect(preview.getByRole('button', { name: 'Save', exact: true })).toHaveClass(/danger/);

  await preview.getByRole('button', { name: 'Cancel' }).click();
  await expect(status).toContainText('Save cancelled');
  await expect(unsaved).toBeVisible();
  const written = () => page.evaluate(() => window.__fakeCore!.emitted.filter((m) => m.type === 'save_result').length);
  expect(await written()).toBe(0);

  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await question.getByRole('button', { name: 'Delete 2 profiles' }).click();
  await preview.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(status).toContainText('Done!');
  await expect(status).toContainText('Added Work.');
  await expect(unsaved).toHaveCount(0);
  expect(await written()).toBe(1);
});

test('Show Save preview off: Save asks nothing more, and the choice survives a reload', async ({ page }) => {
  await page.goto('/');
  const settingsDialog = async () => {
    await page.getByRole('button', { name: 'More', exact: true }).click();
    await page.getByRole('menuitem', { name: 'Settings...' }).click();
    return page.getByRole('dialog', { name: 'Settings' });
  };
  let settings = await settingsDialog();
  const toggle = () => settings.getByRole('checkbox', { name: 'Show Save preview' });
  await expect(toggle()).toBeChecked();
  await toggle().click();
  await expect(toggle()).not.toBeChecked();
  await settings.getByRole('button', { name: 'Close' }).click();

  await openFolder(page);
  await page.evaluate(() => window.__fakeCore!.publish({ unsaved: true }));
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByTestId('status')).toContainText('Done!');
  const asked = () => page.evaluate(() => window.__fakeCore!.emitted.flatMap((m) => (m.type === 'question' ? [m.kind] : [])));
  expect(await asked()).not.toContain('save_preview');

  // A reload starts a new fake core with the preview on; the page gives it the stored choice.
  await page.reload();
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.sent
    .flatMap((m) => (m.type === 'cmd' && m.command.name === 'set_save_preview' ? [m.command.on] : [])))).toEqual([false]);
  settings = await settingsDialog();
  await expect(toggle()).not.toBeChecked();
});

test('a long preview shows the removed profiles first, and the keyboard scrolls the lists', async ({ page }) => {
  // The shell's 600 x 600 minimum at 200% zoom.
  await page.setViewportSize({ width: 300, height: 300 });
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await page.evaluate(() => {
    void window.__fakeCore!.ask({
      kind: 'save_preview', title: 'Save these changes?',
      message: 'Save makes the duckyPad match the app. Nothing is written until you press Save.',
      buttons: { yes: 'Save', no: 'Cancel', danger: true },
      preview: { added: [], changed: Array.from({ length: 30 }, (_, i) => `Profile ${i}`), removed: ['Gone'], other: true, pad_changed: [] },
    });
  });
  const preview = page.getByRole('alertdialog', { name: 'Save these changes?' });
  await expect(preview.getByRole('region', { name: 'Removed profiles' }).getByText('Gone')).toBeInViewport();
  const save = preview.getByRole('button', { name: 'Save', exact: true });
  await expect(save).toBeInViewport({ ratio: 1 });
  await expect(preview.getByRole('heading', { level: 2 })).toBeInViewport({ ratio: 1 });
  const lists = preview.getByRole('group', { name: 'What Save changes' });
  await expect(preview.getByRole('button', { name: 'Cancel' })).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(lists).toBeFocused();
  await page.keyboard.press('End');
  await expect(preview.getByText('Files outside profile folders will change.')).toBeInViewport();
  await expect(save).toBeInViewport({ ratio: 1 });
});
