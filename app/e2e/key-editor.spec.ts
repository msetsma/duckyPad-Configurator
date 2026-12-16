import { expect, type Page, test } from '@playwright/test';
import { keyMenu, openFolder, profileSettings } from './helpers';

// F24 B2: the editor area edits the selected key: its tab, the path row, the one-line key strip (name lines, colour,
// Allow abort, Don't repeat, Add action, the key menu) and the script under it. A knob action has its knob's
// sensitivity in place of a colour. The profile's own settings open from the path row's profile step.
const keys = (page: Page) => page.getByRole('list', { name: 'Keys', exact: true });

test('a key is edited in the editor area: name lines, colour, options and its script', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const editor = page.getByRole('main');
  await expect(editor).toContainText('Select a key on the pad, or open the user header.');

  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(page.getByRole('tablist', { name: 'Editor tabs' }).getByRole('tab', { selected: true })).toContainText('Copy');
  const strip = page.getByRole('group', { name: 'Key', exact: true });
  const line1 = strip.getByRole('textbox', { name: 'Key name', exact: true });
  const line2 = strip.getByRole('textbox', { name: 'Key name line 2' });
  await expect(line1).toHaveAccessibleDescription(/5 letters, 2 lines 4\/5/);
  await line1.press('End');
  await line1.press('Enter');
  await expect(line2).toBeFocused();
  await line2.pressSequentially('All');
  await line2.press('Enter');
  await expect(keys(page).getByText('All')).toBeVisible();
  await expect(strip.getByRole('button', { name: 'Key color' })).toBeVisible();
  await expect(strip.getByRole('switch', { name: 'Allow abort' })).not.toBeChecked();
  await expect(strip.getByRole('switch', { name: "Don't repeat" })).not.toBeChecked();
  const press = page.getByRole('textbox', { name: 'On Press script' });
  await expect(press).toContainText('CONTROL c');

  // The key menu has the options too, and says how each one stands.
  await keyMenu(page, 'Allow abort: off');
  await expect(strip.getByRole('switch', { name: 'Allow abort' })).toBeChecked();
  await page.getByRole('button', { name: 'Key menu' }).click();
  await expect(page.getByRole('menuitem', { name: 'Allow abort: on' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(line2).toHaveValue('All');

  // The profile's settings open from the path row.
  const settings = await profileSettings(page, 'Shortcuts');
  await expect(settings.getByRole('checkbox', { name: 'Dim unused keys' })).toBeVisible();
  await settings.getByRole('button', { name: 'Close' }).click();
  await expect(settings).toHaveCount(0);
});

test('a knob action shows its knob, its sensitivity and no colour', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: /^Encoder 2 push/ }).click();
  await expect(page.getByRole('tablist', { name: 'Editor tabs' }).getByRole('tab', { selected: true })).toContainText('Encoder 2 push');
  const strip = page.getByRole('group', { name: 'Key', exact: true });
  await expect(strip.getByRole('button', { name: 'Key color' })).toHaveCount(0);
  await expect(strip.getByRole('textbox', { name: 'Key name line 2' })).toHaveCount(0);
  await strip.getByRole('textbox', { name: 'Key name', exact: true }).fill('Mute');
  await expect(page.getByRole('list', { name: 'Encoders' }).getByText('Mute')).toBeVisible();
  const sensitive = strip.getByRole('switch', { name: 'Sensitive' });
  await sensitive.click();
  const notice = page.getByRole('alertdialog');
  await expect(notice).toContainText('Only for SMOOTH encoders!');
  await notice.getByRole('button', { name: 'OK' }).click();
  await expect(sensitive).toBeChecked();
  const settings = await profileSettings(page, 'Shortcuts');
  await expect(settings.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' })).toBeChecked();
  await expect(settings.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' })).not.toBeChecked();
});

// Owner issue 13: an empty slot's script box takes the cursor at once; the first text typed makes the key, named K and
// its number, which the name box renames.
test('typing into an empty slot makes a key named K2 there, renamed later', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  const script = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
  await expect(script).toBeFocused();
  await page.keyboard.type('STRING hello');
  await expect(page.getByRole('button', { name: 'Key 2, K2' })).toHaveAttribute('aria-pressed', 'true');
  await expect(script).toHaveText('STRING hello');
  await expect(script).toBeFocused();
  const name = page.getByRole('textbox', { name: 'Key name', exact: true });
  await expect(name).toHaveValue('K2');
  await name.fill('Hi');
  await name.press('Enter');
  await expect(page.getByRole('button', { name: 'Key 2, Hi' })).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.sent
    .filter((m) => m.type === 'cmd' && m.command.name === 'store_script').map((m) => m.type === 'cmd' && m.command)))
    .toContainEqual(expect.objectContaining({ slot: 1, text: 'STRING hello' }));
});
