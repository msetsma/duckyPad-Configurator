import { expect, test } from '@playwright/test';
import { openFolder, scriptCheck } from './helpers';

// The script box under the key strip, its check in the Problems bar (F24 B2), and the user header in its own editor
// tab, opened from the navigator's header card (J16).
test('edit a key script and the user header from the keyboard', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();

  const script = page.getByRole('region', { name: 'Script' });
  const press = script.getByRole('textbox', { name: 'On Press script' });
  const check = scriptCheck(page);
  await expect(press).toHaveText('CONTROL c');
  await expect(check).toHaveText('Code seems OK...');
  // J1: a click on a key puts the cursor at the end of its script.
  await expect(press).toBeFocused();
  await page.keyboard.type('\nNOPE');
  await expect(check).toHaveText('Unknown command: NOPE');
  await expect(press.locator('.cm-line').nth(1)).toHaveClass(/cm-error-line/);
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
  await page.keyboard.press('Control+z');
  await expect(check).toHaveText('Code seems OK...');
  await page.keyboard.press('Escape');
  await expect(script).toBeFocused();

  await script.getByRole('tab', { name: 'On Release' }).click();
  await expect(question).toContainText('For advanced users only!');
  await question.getByRole('button', { name: 'OK' }).click();
  const release = script.getByRole('textbox', { name: 'On Release script' });
  await release.click();
  await page.keyboard.type('STRING up');
  await expect(script.getByRole('tab', { name: 'On Release, has a script' })).toBeVisible();

  const card = page.getByRole('button', { name: /^User header:/ });
  await expect(card).toHaveAccessibleName('User header: Empty: shared code for every key');
  await card.click();
  await expect(card).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('tablist', { name: 'Editor tabs' }).getByRole('tab', { selected: true })).toContainText('User header');
  const box = page.getByRole('textbox', { name: 'User header' });
  await expect(box).toBeFocused();
  await page.keyboard.type('REM shared');
  await expect(check).toHaveText('Code seems OK...');
  await expect(card).toHaveAccessibleName(/^User header: 0 functions, 0 defines/);
});

test('Ctrl+Z still undoes the typed script after a Save that a script error stopped (B195)', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();

  const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
  const check = scriptCheck(page);
  await press.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nNOPE');
  await expect(check).toHaveText('Unknown command: NOPE');

  await page.getByRole('button', { name: 'Save', exact: true }).click();
  for (const text of ['NOPE', 'Backup save failed']) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name: 'OK' }).click();
  }
  await expect(page.getByTestId('status')).toContainText('Save FAILED!');

  await press.click();
  await page.keyboard.press('Control+z');
  await expect(press).toHaveText('CONTROL c');
  await expect(check).toHaveText('Code seems OK...');
});
