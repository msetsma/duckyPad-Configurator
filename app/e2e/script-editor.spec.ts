import { expect, test } from '@playwright/test';

test('edit a key script and the user header from the keyboard', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }
  await expect(page.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();
  // The key grid's click comes with slice 4.4.
  await page.evaluate(() => window.__fakeCore!.send({ type: 'cmd', id: 1, command: { name: 'select_key', slot: 0 } }));
  await page.getByRole('tab', { name: 'Script' }).click();

  const script = page.getByRole('region', { name: 'Script' });
  const press = script.getByRole('textbox', { name: 'On Press script' });
  const check = script.getByRole('status');
  await expect(press).toHaveText('CONTROL c');
  await expect(check).toHaveText('Code seems OK...');
  await press.click();
  await page.keyboard.press('Control+End');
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

  await page.getByRole('button', { name: 'Edit headers' }).click();
  const header = page.getByRole('dialog', { name: 'Edit Headers' });
  const box = header.getByRole('textbox', { name: 'User header' });
  await expect(box).toBeFocused();
  await page.keyboard.type('REM shared');
  await expect(header.getByRole('status')).toHaveText('Code seems OK...');
  await page.keyboard.press('Escape');
  await expect(header).toBeHidden();
  await expect(page.getByRole('button', { name: 'Edit headers' })).toHaveAttribute('data-in-use', '');
});

test('Ctrl+Z still undoes the typed script after a Save that a script error stopped (B195)', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await page.evaluate(() => window.__fakeCore!.send({ type: 'cmd', id: 1, command: { name: 'select_key', slot: 0 } }));
  await page.getByRole('tab', { name: 'Script' }).click();

  const script = page.getByRole('region', { name: 'Script' });
  const press = script.getByRole('textbox', { name: 'On Press script' });
  const check = script.getByRole('status');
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
