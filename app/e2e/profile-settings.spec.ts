import { expect, test } from '@playwright/test';

test('edit profile colors, dimming and encoder sensitivity on a Pro', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Yes' }).click();
  await expect(question).toContainText('use this folder');
  await question.getByRole('button', { name: 'Yes' }).click();

  await page.getByRole('button', { name: 'Background color' }).click();
  const picker = page.getByRole('dialog', { name: 'Background color for Shortcuts profile' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#fafafa');
  await picker.getByRole('button', { name: 'Apply' }).click();
  const keys = page.getByRole('list', { name: 'Keys', exact: true }).getByRole('listitem');
  await expect(keys.first()).toHaveCSS('background-color', 'rgb(250, 250, 250)');
  await expect(keys.first()).toHaveCSS('color', 'rgb(0, 0, 0)');
  await page.getByRole('checkbox', { name: 'Dim unused keys' }).click();
  await expect(keys.nth(1)).toHaveCSS('background-color', 'rgb(250, 250, 250)');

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
  await expect(keys.first()).toHaveCSS('background-color', 'rgb(250, 250, 250)');
  await page.getByRole('tab', { name: 'Media' }).click();
  await expect(upper).not.toBeChecked();
  await expect(lower).toBeChecked();
});
