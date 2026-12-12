import { expect, type Page } from '@playwright/test';
import type { Demo } from './types';

const pause = (page: Page, ms = 600) => page.waitForTimeout(ms);

/** Today's page: open a folder, pick a key, type a line, swap a key, save. */
export const appDemo: Demo = {
  target: 'app',
  async run(page) {
    await pause(page);
    await page.getByRole('button', { name: 'Open folder' }).click();
    const question = page.getByRole('alertdialog');
    await pause(page);
    await question.getByRole('button', { name: 'Open as Pro' }).click();
    await expect(question).toContainText('use this backup on');
    await question.getByRole('button', { name: 'Use on Pro' }).click();
    await pause(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await pause(page);
    await page.getByRole('tab', { name: 'Script', exact: true }).click();
    const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
    await press.click();
    await page.keyboard.press('Control+End');
    await page.keyboard.type('\nSTRING hello', { delay: 70 });
    await pause(page);
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await pause(page, 1200);
  },
};
