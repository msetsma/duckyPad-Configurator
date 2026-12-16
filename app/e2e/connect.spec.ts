import { expect, test } from '@playwright/test';

test('connect: pick one of two duckyPads by keyboard, save its copy and deploy it, with an update offered', async ({ page }) => {
  await page.goto('/');
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const status = page.getByTestId('status');

  await expect(status).toContainText('Firmware: Unknown');
  await expect(button('Connect')).toBeEnabled();
  await page.evaluate(() => {
    window.__fakeCore!.connectSetup = {
      devices: [{ model: 'pro', serial: 'DP24-4F21', firmware: '3.2.0' }, { model: 'pro', serial: 'DP24-77A0', firmware: '3.10.0' }],
      fwUpdate: 'update_available', driveTimeout: false, dumpFails: false,
    };
  });

  await button('Connect').click();
  const picker = page.getByRole('dialog', { name: 'Select a duckyPad' });
  await expect(picker).toContainText('Multiple duckyPads detected!');
  await expect(picker.getByRole('option')).toHaveCount(2);
  await picker.getByRole('option').first().focus();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(picker).toHaveCount(0);
  await expect(status).toContainText('duckyPad Pro connected'); // F8: its pad copy opens
  await expect(page.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();

  const update = button('Firmware (3.10.0): Update available! Click me!');
  await update.click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore?.opened ?? [])).toEqual(['link:firmware_update']);

  await expect(button('Save')).toBeEnabled(); // the link's reply came: Ctrl+S is not dropped as a second command
  await page.keyboard.press('Control+s'); // Save writes the copy: no preview (F8)
  await expect(status).toContainText('Done!');
  await button('Deploy').click();
  await page.getByRole('alertdialog', { name: 'Deploy these changes?' }).getByRole('button', { name: 'Deploy', exact: true }).click();
  // Owner issue 17: Deploy runs in a modal that ends saying so; owner issue 15: Connect then reads Connected, off.
  const deployed = page.getByRole('dialog', { name: 'Deployed to duckyPad Pro' });
  await expect(deployed).toContainText('the duckyPad already matched');
  await deployed.getByRole('button', { name: 'Close' }).click();
  await expect(deployed).toHaveCount(0);
  await expect(page.getByText('On the pad', { exact: true })).toBeVisible();
  await expect(button('Connected')).toHaveAttribute('aria-disabled', 'true');
  await expect(button('Deploy')).toBeEnabled();
});

test('connect with nothing plugged in: the tips, then Cancel leaves the page as it was', async ({ page }) => {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  await page.evaluate(() => {
    window.__fakeCore!.connectSetup = { devices: [], fwUpdate: 'unknown', driveTimeout: false, dumpFails: false };
  });
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(question).toContainText('duckyPad not found!');
  await question.getByRole('button', { name: 'Cancel' }).click();
  await expect(question).toHaveCount(0);
  await expect(page.getByText('No duckyPad loaded')).toBeVisible();
  await expect(page.getByTestId('status')).toContainText('Not connected');
});
