import type { Page } from '@playwright/test';
import type { Demo } from './types';

const pause = (page: Page, ms = 700) => page.waitForTimeout(ms);

/**
 * Usage demo of docs/ui-redesign/mockups/a-studio.html: pick a profile, pick two keys, add a script
 * line, look at the upper knob, preview the 2020 and back, then turn the pad to landscape.
 */
export const studioDemo: Demo = {
  target: { mockup: 'a-studio.html' },
  async run(page) {
    await pause(page, 600);
    await page.getByRole('button', { name: /^Media,/ }).click();
    await pause(page);
    await page.getByRole('button', { name: 'Key 3, Next', exact: true }).click();
    await pause(page, 600);
    await page.getByRole('button', { name: 'Key 13, Mic Off', exact: true }).click();
    await pause(page, 650);
    await page.getByRole('tab', { name: 'Script', exact: true }).click();
    await pause(page, 450);
    await page.locator('#code li[data-line]').last().click();
    await pause(page, 250);
    await page.keyboard.type('\nOLED_PRINT Mic off', { delay: 60 });
    await pause(page, 800);
    await page.getByRole('button', { name: 'Upper knob, RE1', exact: true }).click();
    await pause(page, 900);
    const dp20 = page.getByRole('checkbox', { name: 'Preview as duckyPad 2020' });
    await dp20.check();
    await pause(page, 900);
    await dp20.uncheck();
    await pause(page, 600);
    await page.getByRole('button', { name: 'Landscape', exact: true }).click();
    await pause(page, 1000);
  },
};
