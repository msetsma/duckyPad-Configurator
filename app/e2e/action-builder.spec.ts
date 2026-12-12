import { expect, type Page, test } from '@playwright/test';

// F19: the action builder on the Key tab. A form shows the duckyScript it writes; Add puts it after the script and
// the core checks it; Ctrl Z in the script box takes it back; an empty slot becomes a key; a recorded shortcut.
async function openFolder(page: Page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }
  await expect(page.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();
}

const builder = (page: Page) => page.getByRole('region', { name: 'Action builder' });

test('a media key goes after the script, passes the check and Ctrl Z takes it back', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await builder(page).getByRole('button', { name: 'Media key' }).click();
  await builder(page).getByRole('button', { name: 'Mute' }).click();
  await expect(builder(page).getByLabel('duckyScript it writes')).toHaveText('MK_MUTE');
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  const press = page.getByRole('textbox', { name: 'On Press script' });
  await expect(press).toHaveText(/CONTROL c\s*MK_MUTE/);
  await expect(page.getByRole('region', { name: 'Script' }).getByRole('status')).toHaveText('Code seems OK...');
  await press.click();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(press).not.toContainText('MK_MUTE');
});

test('a recorded shortcut makes a key in an empty slot', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await builder(page).getByRole('button', { name: 'Keyboard shortcut' }).click();
  await builder(page).getByRole('button', { name: 'Key to press: none' }).click();
  await page.keyboard.press('Control+Shift+Escape');
  await expect(builder(page).getByLabel('duckyScript it writes')).toHaveText('CTRL SHIFT ESC');
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  await expect(page.getByRole('button', { name: 'Key 2, Keys' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toHaveText('CTRL SHIFT ESC');
  // Picked again, the key's script is the shortcut form's own, so the builder opens in that form.
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(builder(page).getByRole('group', { name: 'Keyboard shortcut' })).toBeHidden();
  await page.getByRole('button', { name: 'Key 2, Keys' }).click();
  await expect(builder(page).getByRole('group', { name: 'Keyboard shortcut' })).toBeVisible();
  await expect(builder(page).getByRole('button', { name: 'Ctrl' })).toHaveAttribute('aria-pressed', 'true');
});

test('a name typed for an empty slot stays when Add follows at once (B197)', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await builder(page).getByRole('button', { name: 'Media key' }).click();
  await page.getByRole('textbox', { name: 'Key name', exact: true }).fill('Mine');
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toHaveText('MK_VOLUP');
  await expect(page.getByRole('button', { name: 'Key 2, Mine' })).toBeVisible();
});

test('Escape cancels recording and Tab leaves it, keeping the key (B198)', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await builder(page).getByRole('button', { name: 'Keyboard shortcut' }).click();
  await builder(page).getByRole('button', { name: 'Key to press: none' }).click();
  await page.keyboard.press('Control+x');
  const well = builder(page).getByRole('button', { name: /^Key to press/ });
  await well.click();
  await page.keyboard.press('Escape');
  await expect(well).toHaveAccessibleName('Key to press: x');
  await expect(well).toBeFocused();
  await well.click();
  await page.keyboard.press('Tab');
  await expect(well).toHaveAccessibleName('Key to press: x');
  await expect(well).not.toBeFocused();
  await expect(builder(page).getByLabel('duckyScript it writes')).toHaveText('CTRL x');
});
