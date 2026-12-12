import { expect, test } from '@playwright/test';

test('edit profile colors, dimming and encoder sensitivity on a Pro', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: 'Use on Pro' }).click();

  const dim = page.getByRole('checkbox', { name: 'Dim unused keys' });
  await dim.focus();
  await page.keyboard.press('Space');
  await expect(dim).not.toBeChecked();
  await expect(dim).not.toHaveAttribute('aria-readonly', 'true');
  await expect(dim).toBeFocused();
  await page.keyboard.press('Space');
  await expect(dim).toBeChecked();
  const background = page.getByRole('button', { name: 'Background color' });
  await background.click();
  const picker = page.getByRole('dialog', { name: 'Background color for Shortcuts profile' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#fafafa');
  await picker.getByRole('button', { name: 'Apply' }).click();
  const keys = page.getByRole('list', { name: 'Keys', exact: true }).getByRole('listitem');
  await expect(keys.first()).toHaveCSS('--c', '#fafafa');
  await expect(keys.first()).toHaveCSS('color', 'rgb(0, 0, 0)');
  await expect(background).toBeFocused();
  await page.getByRole('checkbox', { name: 'Dim unused keys' }).click();
  await expect(keys.nth(1)).toHaveCSS('--c', '#fafafa');

  const upper = page.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' });
  const lower = page.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' });
  await upper.click();
  await expect(question).toContainText('Only for SMOOTH encoders!');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(upper).toBeChecked();
  await expect(lower).not.toBeChecked();
  await page.getByRole('tab', { name: 'Media' }).click();
  await expect(upper).not.toBeChecked();
  await lower.click();
  await expect(lower).toBeChecked();
  await expect(question).toHaveCount(0);
  await page.getByRole('tab', { name: 'Shortcuts' }).click();
  await expect(upper).toBeChecked();
  await expect(lower).not.toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Dim unused keys' })).not.toBeChecked();
  await expect(keys.first()).toHaveCSS('--c', '#fafafa');
  await page.getByRole('tab', { name: 'Media' }).click();
  await expect(upper).not.toBeChecked();
  await expect(lower).toBeChecked();
});

test('a custom key-down color is turned on, picked and kept per profile', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }

  const toggle = page.getByRole('checkbox', { name: 'Custom key-down color' });
  const color = page.getByRole('button', { name: 'Activation color' });
  await expect(toggle).not.toBeChecked();
  await expect(color).toBeDisabled();
  await toggle.click();
  await expect(toggle).toBeChecked();
  await color.click();
  const picker = page.getByRole('dialog', { name: 'Activation color for Shortcuts profile' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#00ff00');
  await picker.getByRole('button', { name: 'Apply' }).click();
  await expect(picker).toHaveCount(0);
  await expect(page.getByText('Unsaved', { exact: true })).toBeVisible();

  // Ctrl+digit, not the profile list, so the test outlives the list's markup. A shortcut does nothing while a reply
  // is due, and Open folder is off while one is.
  const openFolder = page.getByRole('button', { name: 'Open folder', exact: true });
  await expect(openFolder).toBeEnabled();
  await page.keyboard.press('Control+2');
  await expect(page.getByRole('heading', { name: 'Media', exact: true })).toBeVisible();
  await expect(toggle).not.toBeChecked();
  await expect(openFolder).toBeEnabled();
  await page.keyboard.press('Control+1');
  await expect(page.getByRole('heading', { name: 'Shortcuts', exact: true })).toBeVisible();
  await expect(toggle).toBeChecked();
  await color.click();
  await expect(picker.getByRole('textbox', { name: 'Hex color' })).toHaveValue('#00ff00');
  await picker.getByRole('button', { name: 'Cancel' }).click();
  expect(await page.evaluate(() => window.__fakeCore!.sent.flatMap((msg) => (msg.type === 'cmd'
    && (msg.command.name === 'set_keydown_color_enabled' || msg.command.name === 'set_keydown_color') ? [msg.command] : []))))
    .toEqual([{ name: 'set_keydown_color_enabled', enabled: true }, { name: 'set_keydown_color', color: '#00ff00' }]);
});
