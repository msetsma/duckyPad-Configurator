import { expect, test } from '@playwright/test';

// F18 R12, the audit's §3.3 flow 6: the rare settings and the app update, from the one app menu.

test('Settings: the backups to keep reach the core, a bad count is refused, and the zoom steps and resets', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  const openSettings = async () => {
    await page.getByRole('button', { name: 'More', exact: true }).click();
    await page.getByRole('menuitem', { name: 'Settings...' }).click();
    return page.getByRole('dialog', { name: 'Settings' });
  };
  let settings = await openSettings();
  const keep = settings.getByRole('textbox', { name: 'Backups to keep' });
  await expect(keep).toHaveValue('20');
  await keep.fill('abc');
  await expect(settings).toContainText('Enter a whole number from 1 to 9999.');
  await keep.fill('5');
  await keep.press('Enter');
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.sent
    .flatMap((msg) => (msg.type === 'cmd' && msg.command.name === 'set_backup_keep' ? [msg.command.keep] : []))))
    .toEqual([5]);

  const zoom = settings.getByRole('status', { name: 'Zoom' });
  await expect(zoom).toHaveText('100 %');
  await settings.getByRole('button', { name: 'Zoom in' }).click();
  await expect(zoom).toHaveText('110 %');
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.zoom)).toBe(1.1);
  await settings.getByRole('button', { name: 'Default' }).click();
  await expect(zoom).toHaveText('100 %');
  await settings.getByRole('button', { name: 'Close' }).click();

  settings = await openSettings();
  await expect(settings.getByRole('textbox', { name: 'Backups to keep' })).toHaveValue('5');
});

test('an app update is offered in the menu; a failed install says why, a second one installs the release', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await page.evaluate(() => {
    window.__fakeCore!.updateError = 'network down';
    window.__fakeCore!.publish({ app_update: { text: 'Update to v5.9.0', update_available: true, tag: 'v5.9.0' } });
  });
  const more = page.getByRole('button', { name: 'More (app update available)' });
  const offer = page.getByRole('alertdialog', { name: 'Update available' });
  const openOffer = async () => {
    await more.click();
    await page.getByRole('menuitem', { name: 'Update to v5.9.0' }).click();
    await expect(offer).toContainText('duckyPad Configurator v5.9.0 is available.');
  };

  await openOffer();
  await offer.getByRole('button', { name: 'Install and restart' }).click();
  await expect(offer).toContainText('The update could not be installed: network down');
  await offer.getByRole('button', { name: 'Close' }).click();
  await expect(offer).toHaveCount(0);

  await page.evaluate(() => { window.__fakeCore!.updateError = null; });
  await openOffer();
  await offer.getByRole('button', { name: 'Install and restart' }).click();
  await expect(offer).toHaveCount(0);
  expect(await page.evaluate(() => window.__fakeCore!.installed)).toEqual(['v5.9.0']);
});
