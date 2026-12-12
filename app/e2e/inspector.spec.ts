import { expect, type Page, test } from '@playwright/test';

// F18 R5: one inspector driven by the selection. A key shows its name, colour, options and scripts together; the
// Script tab folds the name away; a knob action has its own fields; nothing selected shows the profile's settings.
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

const keys = (page: Page) => page.getByRole('list', { name: 'Keys', exact: true });

test('a key is edited in one panel: name lines, colour, options and its script', async ({ page }) => {
  await openFolder(page);
  await expect(page.getByRole('checkbox', { name: 'Dim unused keys' })).toBeVisible();

  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(page.getByRole('heading', { name: 'Key 1' })).toBeVisible();
  const line1 = page.getByRole('textbox', { name: 'Key name', exact: true });
  const line2 = page.getByRole('textbox', { name: 'Key name line 2' });
  await expect(line1).toHaveAccessibleDescription(/5 letters, 2 lines 4\/5/);
  await line1.press('End');
  await line1.press('Enter');
  await expect(line2).toBeFocused();
  await line2.pressSequentially('All');
  await line2.press('Enter');
  await expect(keys(page).getByText('All')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Key color' })).toBeVisible();
  const press = page.getByRole('textbox', { name: 'On Press script' });
  await expect(press).toContainText('CONTROL c');

  await page.getByRole('tab', { name: 'Script', exact: true }).click();
  await expect(line1).toBeHidden();
  await expect(page.getByRole('button', { name: 'Remove key' })).toBeHidden();
  await expect(page.getByRole('checkbox', { name: 'Press any key to abort' })).toBeVisible();
  await expect(press).toBeVisible();
  await page.getByRole('tab', { name: 'Key', exact: true }).click();
  await expect(line2).toHaveValue('All');
});

test('a knob action shows its knob, its sensitivity and no colour', async ({ page }) => {
  await openFolder(page);
  await page.getByRole('button', { name: /^Encoder 2 push/ }).click();
  await expect(page.getByRole('heading', { name: 'Lower knob, press' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Key color' })).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Key name', exact: true }).fill('Mute');
  await expect(page.getByRole('list', { name: 'Encoders' }).getByText('Mute')).toBeVisible();
  const sensitivity = page.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' });
  await sensitivity.click();
  const notice = page.getByRole('alertdialog');
  await expect(notice).toContainText('Only for SMOOTH encoders!');
  await notice.getByRole('button', { name: 'OK' }).click();
  await expect(sensitivity).toBeChecked();
  await page.getByRole('tab', { name: 'Profile' }).click();
  await expect(page.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' })).toBeChecked();
});
