import type { Page } from '@playwright/test';

const pause = (page: Page, ms = 600) => page.waitForTimeout(ms);

/** Today's page: open a folder, pick a key, type a line, save. Keep it under about 12 s. */
export async function appDemo(page: Page): Promise<void> {
  await pause(page);
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await pause(page);
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await pause(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await pause(page);
  await page.getByRole('textbox', { name: 'On Press script' }).click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nSTRING hello', { delay: 70 });
  await pause(page);
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await pause(page);
  await page.getByRole('alertdialog').or(page.getByRole('dialog')).getByRole('button', { name: 'Save', exact: true }).click();
  await pause(page, 1200);
}
