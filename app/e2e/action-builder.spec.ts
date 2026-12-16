import { expect, type Page, test } from '@playwright/test';
import { openFolder as open, palette, scriptCheck } from './helpers';

// F19, F24 B2: the action builder, in the "Add an action" dialog that the key strip's Add action and Ctrl+K open. A
// form shows the duckyScript it writes; Add puts it after the script and the core checks it; Ctrl Z in the script box
// takes it back; an empty slot becomes a key; a recorded shortcut.
async function openFolder(page: Page) {
  await page.goto('/');
  await open(page);
}

const dialog = (page: Page) => page.getByRole('dialog', { name: 'Add an action' });
const builder = (page: Page) => dialog(page).getByRole('region', { name: 'Action builder' });

/** Picks the slot and opens the builder from the key strip's Add action. */
async function addAction(page: Page, slot: string) {
  await page.getByRole('button', { name: slot }).click();
  await expect(page.getByRole('button', { name: slot })).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('group', { name: 'Key', exact: true }).getByRole('button', { name: 'Add action' }).click();
  await expect(builder(page)).toBeVisible();
}

test('a media key goes after the script, passes the check and Ctrl Z takes it back', async ({ page }) => {
  await openFolder(page);
  await addAction(page, 'Key 1, Copy');
  await builder(page).getByRole('button', { name: 'Media key' }).click();
  await builder(page).getByRole('button', { name: 'Mute' }).click();
  await expect(builder(page).getByLabel('duckyScript it writes')).toHaveText('MK_MUTE');
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  await expect(dialog(page)).toHaveCount(0);
  const press = page.getByRole('textbox', { name: 'On Press script' });
  await expect(press).toHaveText(/CONTROL c\s*MK_MUTE/);
  await expect(scriptCheck(page)).toHaveText('Code seems OK...');
  await press.click();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(press).not.toContainText('MK_MUTE');
});

test('a recorded shortcut makes a key in an empty slot', async ({ page }) => {
  await openFolder(page);
  await addAction(page, 'Key 2, empty');
  await builder(page).getByRole('button', { name: 'Keyboard shortcut' }).click();
  await builder(page).getByRole('button', { name: 'Key to press: none' }).click();
  await page.keyboard.press('Control+Shift+Escape');
  await expect(builder(page).getByLabel('duckyScript it writes')).toHaveText('CTRL SHIFT ESC');
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  await expect(page.getByRole('button', { name: 'Key 2, Keys' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toHaveText('CTRL SHIFT ESC');
  // Picked again, the key's script is the shortcut form's own, so the builder opens in that form.
  await addAction(page, 'Key 1, Copy');
  await expect(builder(page).getByRole('group', { name: 'Keyboard shortcut' })).toBeHidden();
  await dialog(page).getByRole('button', { name: 'Close' }).click();
  await addAction(page, 'Key 2, Keys');
  await expect(builder(page).getByRole('group', { name: 'Keyboard shortcut' })).toBeVisible();
  await expect(builder(page).getByRole('button', { name: 'Ctrl' })).toHaveAttribute('aria-pressed', 'true');
});

test('a name typed for an empty slot stays when Add follows at once (B197)', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await page.getByRole('textbox', { name: 'Key name', exact: true }).fill('Mine');
  // Ctrl+K opens the builder on its action; the typed name has not gone to the core yet.
  await palette(page, 'add action: media', /^Add action: Media key/);
  await builder(page).getByRole('button', { name: 'Add to On Press' }).click();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toHaveText('MK_VOLUP');
  await expect(page.getByRole('button', { name: 'Key 2, Mine' })).toBeVisible();
});

test('Escape cancels recording and Tab leaves it, keeping the key (B198)', async ({ page }) => {
  await openFolder(page);
  await addAction(page, 'Key 1, Copy');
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
  // Escape while recording stops the recording only; a second Escape closes the dialog.
  await expect(dialog(page)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog(page)).toHaveCount(0);
});
