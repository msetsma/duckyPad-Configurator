import { expect, test, type Page, type TestInfo } from '@playwright/test';
import { mkdirSync, renameSync } from 'node:fs';
import { join } from 'node:path';

// Each scene drives the page into one state and saves shots-out/<theme>/<scene>.png.
// `SHOTS_ONLY=<name>` runs one scene. Videos (SHOTS_VIDEO=1) land next to the PNGs as .webm.
const OUT = join(import.meta.dirname, '..', 'shots-out');

async function snap(page: Page, info: TestInfo, name: string) {
  const dir = join(OUT, info.project.name);
  mkdirSync(dir, { recursive: true });
  await page.waitForTimeout(150);
  await page.screenshot({ path: join(dir, `${name}.png`) });
}

async function openFolder(page: Page, pro = true, profiles = 2) {
  await page.evaluate((count) => { window.__fakeCore!.profileCount = count; }, profiles);
  await page.getByRole('button', { name: 'Open folder' }).click();
  const question = page.getByRole('alertdialog');
  await expect(question).toContainText('made from');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await expect(question).toContainText('use this backup on');
  await question.getByRole('button', { name: pro ? 'Use on Pro' : 'Use on 2020' }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
}

async function connectPro(page: Page) {
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled();
}

/** A new profile, sent as the profile list would send it. */
async function addProfile(page: Page, name: string) {
  await page.evaluate((newName) => {
    void window.__fakeCore!.send({ type: 'cmd', id: 9000, command: { name: 'new_profile', new_name: newName } });
  }, name);
  await expect(page.getByText('Unsaved', { exact: true })).toBeVisible();
}

async function contactSheet(page: Page, info: TestInfo, frames: readonly Buffer[]) {
  const cells = frames
    .map((png, i) => `<figure><img src="data:image/png;base64,${png.toString('base64')}"><figcaption>${i + 1}</figcaption></figure>`)
    .join('');
  await page.setViewportSize({ width: 1920, height: 400 });
  await page.setContent(`<style>body{margin:0;background:#222;display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:8px}
    figure{margin:0;position:relative}img{width:100%;display:block}
    figcaption{position:absolute;top:4px;left:4px;background:#000c;color:#fff;font:bold 14px sans-serif;padding:2px 6px}</style>${cells}`);
  const dir = join(OUT, info.project.name);
  mkdirSync(dir, { recursive: true });
  await page.screenshot({ path: join(dir, '99-tour-sheet.png'), fullPage: true, scale: 'css' });
}

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const savePreview = (page: Page) => page.getByRole('alertdialog', { name: 'Save these changes?' });

/** A Connect with nothing plugged in, its question cancelled: the empty state with the core's hint. */
async function noDevice(page: Page) {
  await page.evaluate(() => {
    window.__fakeCore!.connectSetup = { devices: [], fwUpdate: 'unknown', driveTimeout: false, dumpFails: false };
  });
  await button(page, 'Connect a duckyPad').click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByRole('note', { name: 'duckyPad not found!' })).toBeVisible();
}

/** Copy Key 1 of Shortcuts, then select the empty Key 3 of Media. */
async function copyToMedia(page: Page) {
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await button(page, 'Copy key').click();
  await expect(button(page, 'Paste key')).toBeEnabled();
  await page.getByRole('tab', { name: 'Media' }).click();
  await page.getByRole('button', { name: 'Key 3, empty' }).click();
  await expect(page.getByRole('button', { name: 'Key 3, empty' })).toHaveAttribute('aria-pressed', 'true');
}

const SCENES: Record<string, (page: Page, info: TestInfo) => Promise<void>> = {
  async '01-empty'(page, info) {
    await expect(button(page, 'Connect a duckyPad')).toBeEnabled();
    await snap(page, info, '01-empty');
  },
  async '20-no-device'(page, info) {
    await noDevice(page);
    await snap(page, info, '20-no-device');
  },
  async '21-no-device-narrow'(page, info) {
    await page.setViewportSize({ width: 900, height: 640 });
    await noDevice(page);
    await snap(page, info, '21-no-device-narrow');
  },
  async '02-pro-loaded'(page, info) {
    await openFolder(page);
    await snap(page, info, '02-pro-loaded');
  },
  async '03-2020-loaded'(page, info) {
    await openFolder(page, false);
    await snap(page, info, '03-2020-loaded');
  },
  async '04-key-selected'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await snap(page, info, '04-key-selected');
  },
  async '05-script-error'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await page.getByRole('tab', { name: 'Script', exact: true }).click();
    const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
    await press.click();
    await page.keyboard.press('Control+End');
    await page.keyboard.type('\nNOT_A_COMMAND');
    await page.waitForTimeout(400);
    await snap(page, info, '05-script-error');
  },
  async '06-headers'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Edit headers' }).click();
    await expect(page.getByRole('dialog', { name: 'Edit Headers' })).toBeVisible();
    await snap(page, info, '06-headers');
  },
  async '07-more-menu'(page, info) {
    await openFolder(page);
    await button(page, 'More').click();
    await expect(page.getByRole('menuitem').first()).toBeVisible();
    await snap(page, info, '07-more-menu');
  },
  async '08-question'(page, info) {
    await page.getByRole('button', { name: 'Open folder' }).click();
    await expect(page.getByRole('alertdialog')).toBeVisible();
    await snap(page, info, '08-question');
  },
  async '09-connect-picker'(page, info) {
    await page.evaluate(() => {
      window.__fakeCore!.connectSetup = {
        devices: [{ model: 'pro', serial: 'DP24-4F21', firmware: '3.2.0' }, { model: 'pro', serial: 'DP24-77A0', firmware: '3.10.0' }],
        fwUpdate: 'update_available', driveTimeout: false, dumpFails: false,
      };
    });
    await button(page, 'Connect').click();
    await expect(page.getByRole('dialog', { name: 'Select a duckyPad' })).toBeVisible();
    await snap(page, info, '09-connect-picker');
  },
  async '10-settings'(page, info) {
    await button(page, 'More').click();
    await page.getByRole('menuitem', { name: 'Settings...' }).click();
    await expect(page.getByRole('dialog', { name: 'Settings' })).toBeVisible();
    await snap(page, info, '10-settings');
  },
  async '12-shortcuts'(page, info) {
    await page.keyboard.press('Shift+Slash');
    await expect(page.getByRole('dialog', { name: 'Keyboard shortcuts' })).toBeVisible();
    await snap(page, info, '12-shortcuts');
  },
  async '13-knob-action'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: /^Encoder 1 turn right/ }).click();
    await page.getByRole('textbox', { name: 'Key name', exact: true }).fill('Vol+');
    await expect(page.getByRole('textbox', { name: 'On Press script' })).toBeVisible();
    await snap(page, info, '13-knob-action');
  },
  async '14-profile-settings'(page, info) {
    await openFolder(page);
    await page.getByRole('checkbox', { name: 'Custom key-down color' }).click();
    await expect(page.getByRole('button', { name: 'Activation color' })).toBeEnabled();
    await snap(page, info, '14-profile-settings');
  },
  // F18 R4: the case turns a quarter left for a landscape profile; a selected knob action rings its knob.
  async '15-pro-landscape'(page, info) {
    await openFolder(page);
    await button(page, 'Rotate').click();
    await expect(button(page, 'Rotate')).toHaveAttribute('aria-pressed', 'true');
    await page.getByRole('button', { name: /^Encoder 1 turn left/ }).click();
    await page.waitForTimeout(400);
    await snap(page, info, '15-pro-landscape');
  },
  async '16-2020-landscape'(page, info) {
    await openFolder(page, false);
    await button(page, 'Rotate').click();
    await expect(button(page, 'Rotate')).toHaveAttribute('aria-pressed', 'true');
    await page.waitForTimeout(400);
    await snap(page, info, '16-2020-landscape');
  },
  // F18 R9: Save's steps in the status bar while it waits at a question, and how it ended.
  async '30-save-steps'(page, info) {
    await connectPro(page);
    await page.evaluate(() => {
      window.__fakeCore!.saveSetup = { skipped: [], staleKeyFiles: ['profile_Shortcuts/key3.txt'], failSync: false };
    });
    await button(page, 'Save').click();
    await expect(page.getByRole('list', { name: 'Save steps' })).toBeVisible();
    await snap(page, info, '30-save-steps');
  },
  async '31-save-done'(page, info) {
    await connectPro(page);
    await addProfile(page, 'Photo');
    await button(page, 'Save').click();
    await savePreview(page).getByRole('button', { name: 'Save', exact: true }).click();
    await expect(page.getByTestId('status')).toContainText('Added Photo.');
    await snap(page, info, '31-save-done');
  },
  async '32-save-refused'(page, info) {
    await openFolder(page);
    await page.evaluate(() => window.__fakeCore!.publish({ max_profiles: 1, unsaved: true }));
    await button(page, 'Save').click();
    await page.getByRole('alertdialog').getByRole('button', { name: 'OK' }).click();
    await expect(page.getByTestId('status')).toContainText('Save cancelled');
    await snap(page, info, '32-save-refused');
  },
  async '33-save-eject-failed'(page, info) {
    await connectPro(page);
    await page.evaluate(() => {
      window.__fakeCore!.saveSetup = { skipped: [], staleKeyFiles: [], failSync: false, eject: 'timeout' };
    });
    await addProfile(page, 'Photo');
    await button(page, 'Save').click();
    await savePreview(page).getByRole('button', { name: 'Save', exact: true }).click();
    await page.getByRole('alertdialog').getByRole('button', { name: 'OK' }).click();
    await expect(page.getByTestId('status')).toContainText('Saved, but not ejected');
    await snap(page, info, '33-save-eject-failed');
  },
  // F21: the Save preview, after the last question and before any write. A Save that adds and changes profiles.
  async '34-save-preview'(page, info) {
    await connectPro(page);
    await addProfile(page, 'Photo');
    await page.getByRole('tab', { name: 'Media', exact: true }).click();
    await page.evaluate(() => window.__fakeCore!.send({ type: 'cmd', id: 9002, command: { name: 'set_profile_color', color: '#2d7d46' } }));
    await button(page, 'Save').click();
    await expect(savePreview(page).getByRole('region', { name: 'Changed profiles' })).toBeVisible();
    await snap(page, info, '34-save-preview');
  },
  // F21: a Save that removes profiles: after the delete question the preview lists them and Save is a danger button.
  async '35-save-preview-removed'(page, info) {
    await openFolder(page, true, 8);
    const question = page.getByRole('alertdialog');
    for (const index of [3, 3]) {
      await page.evaluate((row) => {
        void window.__fakeCore!.send({ type: 'cmd', id: 9100 + row, command: { name: 'select_profile', index: row } });
      }, index);
      await page.evaluate(() => void window.__fakeCore!.send({ type: 'cmd', id: 9200, command: { name: 'remove_profile' } }));
      await question.getByRole('button', { name: 'Remove profile' }).click();
    }
    await addProfile(page, 'Streaming');
    await button(page, 'Save').click();
    await question.getByRole('button', { name: 'Delete 2 profiles' }).click();
    await expect(savePreview(page).getByRole('region', { name: 'Removed profiles' })).toBeVisible();
    await snap(page, info, '35-save-preview-removed');
  },
  // F20: Ctrl+K over a loaded Pro, after Media was shown, so its keys are found too.
  async '50-command-palette'(page, info) {
    await openFolder(page);
    await page.getByRole('tab', { name: 'Media' }).click();
    await page.getByRole('tab', { name: 'Shortcuts' }).click();
    await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toBeVisible();
    await page.keyboard.press('ControlOrMeta+k');
    await page.keyboard.type('p');
    await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();
    await snap(page, info, '50-command-palette');
  },
  // F22c: Key 1 of Shortcuts copied, an empty slot of Media selected (Paste key on), then the key pasted there.
  async '51-key-copied'(page, info) {
    await copyToMedia(page);
    await snap(page, info, '51-key-copied');
  },
  async '52-key-pasted'(page, info) {
    await copyToMedia(page);
    await button(page, 'Paste key').click();
    await expect(button(page, 'Undo paste')).toBeVisible();
    await snap(page, info, '52-key-pasted');
  },
  async '53-snippet-library'(page, info) {
    await copyToMedia(page);
    await page.getByRole('tab', { name: 'Snippets' }).click();
    await page.getByRole('textbox', { name: 'Snippet name' }).fill('Copy selection');
    await button(page, 'Save snippet').click();
    await expect(button(page, 'Insert')).toBeEnabled();
    await snap(page, info, '53-snippet-library');
  },
  // F19: the action builder on the Key tab, its tiles, then a form with the line it writes, then the line added.
  async '40-builder-tiles'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await snap(page, info, '40-builder-tiles');
  },
  async '41-builder-shortcut'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    const builder = page.getByRole('region', { name: 'Action builder' });
    await builder.getByRole('button', { name: 'Keyboard shortcut' }).click();
    await builder.getByRole('button', { name: 'Key to press: none' }).click();
    await page.keyboard.press('Control+Shift+Escape');
    await snap(page, info, '41-builder-shortcut');
  },
  async '42-builder-added'(page, info) {
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 2, empty' }).click();
    const builder = page.getByRole('region', { name: 'Action builder' });
    await builder.getByRole('button', { name: 'Type text' }).click();
    await builder.getByRole('textbox', { name: 'Words to type' }).fill('Hello there');
    await builder.getByRole('button', { name: 'Add to On Press' }).click();
    await expect(page.getByRole('button', { name: 'Key 2, Text' })).toBeVisible();
    await page.waitForTimeout(700);
    await snap(page, info, '42-builder-added');
  },
  async '43-builder-narrow'(page, info) {
    await page.setViewportSize({ width: 900, height: 640 });
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await page.getByRole('region', { name: 'Action builder' }).getByRole('button', { name: 'Mouse' }).click();
    await page.getByRole('region', { name: 'Action builder' }).getByRole('button', { name: 'Move' }).click();
    await snap(page, info, '43-builder-narrow');
  },
  // The main flow at a human pace, for video review (`pnpm shots --video --only=tour`).
  // Each beat also saves a frame; the frames end up in one contact sheet, 99-tour-sheet.png.
  async '99-tour'(page, info) {
    const frames: Buffer[] = [];
    const beat = async () => {
      await page.waitForTimeout(700);
      frames.push(await page.screenshot({ scale: 'css' }));
    };
    await beat();
    await openFolder(page);
    await beat();
    await page.getByRole('tab', { name: 'Media' }).click();
    await beat();
    await page.getByRole('tab', { name: 'Shortcuts' }).click();
    const copy = page.getByRole('button', { name: 'Key 1, Copy' });
    await copy.click();
    await beat();
    await page.getByRole('tab', { name: 'Script', exact: true }).click();
    const press = page.getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' });
    await press.click();
    await page.keyboard.press('Control+End');
    await page.keyboard.type('\nDELAY 50\nSTRING hello', { delay: 60 });
    await beat();
    await page.getByRole('button', { name: 'Key 1, Copy' }).dragTo(page.getByRole('button', { name: 'Key 6, empty' }));
    await beat();
    await button(page, 'More').click();
    await beat();
    await page.keyboard.press('Escape');
    await button(page, 'Save').click();
    await page.waitForTimeout(1500);
    await beat();
    await contactSheet(page, info, frames);
  },
  async '11-narrow'(page, info) {
    await page.setViewportSize({ width: 900, height: 640 });
    await openFolder(page);
    await page.getByRole('button', { name: 'Key 1, Copy' }).click();
    await snap(page, info, '11-narrow');
  },
  // F18 R6: 30 profiles, a few with problems; the open one lists its keys with their script marks.
  async '17-profile-list'(page, info) {
    await openFolder(page, true, 30);
    await page.getByRole('tab', { name: 'Discord', exact: true }).click();
    await page.getByRole('button', { name: 'Key 2, Paste', exact: true }).click();
    await snap(page, info, '17-profile-list');
    await page.getByRole('searchbox', { name: 'Filter profiles' }).fill('o');
    await page.getByRole('tab', { name: 'Zoom', exact: true }).click({ button: 'right' });
    await expect(page.getByRole('menuitem', { name: 'Rename' })).toBeVisible();
    await snap(page, info, '18-profile-menu');
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 900, height: 640 });
    await snap(page, info, '19-profile-list-narrow');
  },
};

const only = process.env.SHOTS_ONLY;
for (const [name, run] of Object.entries(SCENES)) {
  if (only && !name.includes(only)) continue;
  test(name, async ({ page }, info) => {
    await page.goto('/');
    // The status bar mounts before the fake core replies and the app installs its keyboard shortcuts.
    await expect(page.getByTestId('status')).toContainText('Not connected');
    await run(page, info);
    const video = page.video();
    if (!video) return;
    await page.close();
    const dir = join(OUT, info.project.name);
    mkdirSync(dir, { recursive: true });
    renameSync(await video.path(), join(dir, `${name}.webm`));
  });
}
