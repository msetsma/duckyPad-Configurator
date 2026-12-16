import { expect, test } from '@playwright/test';
import { keyMenu, profileSettings, room } from './helpers';

test('select, drag to swap, carry with the keyboard and rotate on a Pro', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }

  const copy = page.getByRole('button', { name: 'Key 1, Copy' });
  await copy.click();
  await expect(copy).toHaveAttribute('aria-pressed', 'true');

  // A real pointer drag: the drop target comes from elementFromPoint, not the event target.
  await copy.dragTo(page.getByRole('button', { name: 'Key 6, empty' }));
  const moved = page.getByRole('button', { name: 'Key 6, Copy' });
  await expect(moved).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();

  // Keyboard: M carries the key, an arrow picks the slot, Enter drops it there.
  await moved.focus();
  await page.keyboard.press('m');
  await expect(page.getByText(/^Moving Key 6/)).toBeVisible();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Key 7, Copy' })).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Control+z');
  await expect(page.getByRole('button', { name: 'Key 6, Copy' })).toHaveAttribute('aria-pressed', 'true');

  await page.getByRole('button', { name: 'Rotate', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Rotate', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('list', { name: 'Keys', exact: true }).getByRole('button').first()).toHaveAccessibleName('Key 4, empty');
});

test('remove a key and bring it back with Ctrl+Z or the Undo button (K10)', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }

  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await keyMenu(page, 'Remove key');
  await expect(page.getByRole('button', { name: 'Key 1, empty' })).toBeVisible();
  const undo = page.getByRole('button', { name: 'Undo remove key' });
  await expect(undo).toBeEnabled();

  // Right after Remove key, Ctrl+Z undoes the removal: the focus stays where the pad's Ctrl+Z reaches it.
  await page.keyboard.press('Control+z');
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toContainText('CONTROL c');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeHidden();

  await keyMenu(page, 'Remove key');
  await expect(undo).toBeEnabled();
  await undo.click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('button', { name: 'Undo', exact: true })).toBeDisabled();
});

test('the key tools buttons remove and duplicate a key, and Undo takes each back (owner 24, 43)', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }

  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const tools = page.getByRole('group', { name: 'Key tools' });
  await tools.getByRole('button', { name: 'Remove key' }).click();
  await expect(page.getByRole('button', { name: 'Key 1, empty' })).toBeVisible();
  await page.getByRole('button', { name: 'Undo remove key' }).click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');

  // Duplicate fills the next empty slot with a copy; Undo empties it again.
  await tools.getByRole('button', { name: 'Duplicate key' }).click();
  const copies = page.getByRole('list', { name: 'Keys', exact: true }).getByRole('button', { name: /, Copy$/ });
  await expect(copies).toHaveCount(2);
  await page.getByRole('button', { name: 'Undo duplicate key' }).click();
  await expect(copies).toHaveCount(1);
});

test('a 2020 shows 15 keys and none of the Pro parts; the Pro link is in Settings (G1, G13)', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: 'Use on 2020' }).click(); // to use on a 2020

  await expect(page.getByRole('list', { name: 'Keys', exact: true }).getByRole('listitem')).toHaveCount(15);
  await expect(page.getByRole('list', { name: /^Knob \d actions$/ })).toHaveCount(0);
  await expect(page.getByRole('list', { name: 'Expansion channels' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: /^(Encoders|Expansion module)/ })).toHaveCount(0);
  await expect(page.getByRole('button', { name: /module$/ })).toHaveCount(0);
  await expect(page.getByText(/None on this duckyPad/)).toHaveCount(0); // no stand-in text for missing encoders or modules (D1)
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const settings = await profileSettings(page, 'Shortcuts');
  await expect(settings.getByRole('checkbox', { name: 'Dim unused keys' })).toBeVisible();
  await expect(settings.getByRole('checkbox', { name: /encoder sensitivity/ })).toHaveCount(0);
  await settings.getByRole('button', { name: 'Close' }).click();

  await room(page, 'Settings');
  await expect(page.getByRole('button', { name: 'Check out duckyPad Pro' })).toBeVisible();
});
