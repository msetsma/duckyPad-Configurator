import { expect, type Page } from '@playwright/test';
import { glideClick, showPointer } from './pointer';
import type { Demo } from './types';

const pause = (page: Page, ms = 600) => page.waitForTimeout(ms);

/** Today's page: open a folder, pick a key, type a line, swap a key, save. */
export const appDemo: Demo = {
  target: 'app',
  async run(page) {
    await showPointer(page);
    await pause(page);
    await glideClick(page, page.getByRole('button', { name: 'Open folder' }));
    const question = page.getByRole('alertdialog');
    await pause(page);
    await glideClick(page, question.getByRole('button', { name: 'Yes' }));
    await expect(question).toContainText('use this folder');
    await glideClick(page, question.getByRole('button', { name: 'Yes' }), 400);
    await pause(page);
    await glideClick(page, page.getByRole('button', { name: 'Key 1, Copy' }));
    await pause(page);
    await glideClick(page, page.getByRole('tab', { name: 'Script', exact: true }));
    const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
    await glideClick(page, press);
    await page.keyboard.press('Control+End');
    await page.keyboard.type('\nSTRING hello', { delay: 70 });
    await pause(page);
    await glideClick(page, page.getByRole('button', { name: 'Save', exact: true }));
    await pause(page, 1200);
  },
};
