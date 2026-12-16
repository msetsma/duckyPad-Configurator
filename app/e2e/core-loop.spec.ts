import { expect, type Page, test } from '@playwright/test';
import { keyMenu, scriptCheck } from './helpers';

// F18 R12: the core loop of the audit's §3.2 on each target the fake core offers. Get a device in, pick a profile,
// pick a key, change it, Save, and read what the Save changed. F8: with a pad connected, Save writes its copy and
// Deploy writes the pad.

/** The commands named `name` that the page sent to the fake core, in order. */
function sent(page: Page, name: string): Promise<unknown[]> {
  return page.evaluate((wanted) => window.__fakeCore!.sent
    .flatMap((msg) => (msg.type === 'cmd' && msg.command.name === wanted ? [msg.command] : [])), name);
}

const heading = (page: Page, name: string) => page.getByRole('heading', { name, exact: true });

/** A shortcut does nothing while a reply is due; Open folder is off meanwhile. */
async function press(page: Page, key: string): Promise<void> {
  await expect(page.getByRole('button', { name: 'Open folder', exact: true })).toBeEnabled();
  await page.keyboard.press(key);
}

test('2020 over USB: Connect, pick a profile by shortcut, change a key, Save, Deploy and read what changed', async ({ page }) => {
  await page.goto('/');
  const status = page.getByTestId('status');
  await expect(status).toContainText('Not connected');
  await page.evaluate(() => {
    window.__fakeCore!.connectSetup = {
      devices: [{ model: 'dp20', serial: 'DP20-1A2B', firmware: '3.1.0' }], fwUpdate: 'up_to_date', driveTimeout: false, dumpFails: false,
    };
  });
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(status).toContainText('duckyPad 2020 connected');
  await expect(status).toContainText('Firmware (3.1.0): Up to date');
  await expect(page.getByRole('group', { name: 'duckyPad 2020' }).getByRole('listitem')).toHaveCount(15);

  // Pick a profile: Ctrl+2, then Page Up and Page Down.
  await press(page, 'Control+2');
  await expect(heading(page, 'Media')).toBeVisible();
  await press(page, 'PageUp');
  await expect(heading(page, 'Shortcuts')).toBeVisible();
  await press(page, 'PageDown');
  await expect(heading(page, 'Media')).toBeVisible();
  expect(await sent(page, 'select_profile')).toEqual([
    { name: 'select_profile', index: 1 }, { name: 'select_profile', index: 0 }, { name: 'select_profile', index: 1 },
  ]);

  // Pick a key and change its name (one line on a 2020), colour and options.
  await page.getByRole('button', { name: 'Key 1, Play' }).click();
  const name = page.getByRole('textbox', { name: 'Key name', exact: true });
  await expect(page.getByRole('textbox', { name: 'Key name line 2' })).toHaveCount(0);
  await name.fill('Stop');
  await name.press('Enter');
  await expect(page.getByRole('button', { name: 'Key 1, Stop' })).toHaveAttribute('aria-pressed', 'true');
  await keyMenu(page, 'Use a color of its own');
  await page.getByRole('button', { name: 'Key menu' }).click();
  await expect(page.getByRole('menuitem', { name: "Use the profile's color" })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Key color', exact: true }).click();
  const picker = page.getByRole('dialog', { name: 'Key color for Stop' });
  await picker.getByRole('textbox', { name: 'Hex color' }).fill('#ff0000');
  await picker.getByRole('button', { name: 'Apply' }).click();
  await expect(picker).toHaveCount(0);
  const repeat = page.getByRole('switch', { name: "Don't repeat" });
  await repeat.click();
  await expect(repeat).toBeChecked();
  expect(await sent(page, 'set_key_color')).toEqual([{ name: 'set_key_color', color: '#ff0000' }]);
  expect(await sent(page, 'set_dont_repeat')).toEqual([{ name: 'set_dont_repeat', value: true }]);
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();

  // Save it into the copy, then put it on the pad: the result names the changed profile, and nothing is unsaved after.
  await press(page, 'Control+s');
  await expect(status).toContainText('Done!');
  await expect(page.getByText('Not deployed (1 profile)', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Deploy', exact: true }).click();
  const preview = page.getByRole('alertdialog', { name: 'Deploy these changes?' });
  await expect(preview.getByRole('region', { name: 'Changed profiles' })).toHaveText(/Media/);
  await preview.getByRole('button', { name: 'Deploy', exact: true }).click();
  await expect(status).toContainText('Done!');
  await expect(status).toContainText('Changed Media.');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);
  expect(await sent(page, 'save')).toHaveLength(1);
  expect(await sent(page, 'deploy')).toHaveLength(1);
});

test('Pro from a folder by Ctrl+O: turn the module page by key, then Deploy to its drive while the eject times out', async ({ page }) => {
  await page.goto('/');
  const status = page.getByTestId('status');
  const question = page.getByRole('alertdialog');
  await expect(status).toContainText('Not connected');
  await press(page, 'Control+o');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', 'Use on Pro']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }
  await expect(status).toContainText('Local folder (duckyPad Pro)');
  await expect(heading(page, 'Expansion module 1')).toBeVisible();
  await press(page, ']');
  await expect(heading(page, 'Expansion module 2')).toBeVisible();
  await press(page, '[');
  await expect(heading(page, 'Expansion module 1')).toBeVisible();

  // Connect replaces the folder with the Pro's copy; its Deploy saves the copy, then adds the eject and the restart.
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(status).toContainText('duckyPad Pro connected');
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await page.getByRole('switch', { name: 'Allow abort' }).click();
  await page.evaluate(() => {
    window.__fakeCore!.saveSetup = { skipped: [], staleKeyFiles: [], failSync: false, eject: 'timeout' };
  });
  await page.getByRole('button', { name: 'Deploy', exact: true }).click();
  await question.getByRole('button', { name: 'Deploy', exact: true }).click(); // the preview
  await expect(question).toContainText('Do not unplug the duckyPad');
  // Owner issue 17: the stages show in Deploy's modal (the status bar has them too).
  const running = page.getByRole('dialog', { name: 'Deploying to duckyPad Pro' });
  const steps = running.getByRole('list', { name: 'Save steps' });
  await expect(steps.getByRole('listitem')).toHaveText(['Compile', 'Backup', 'Write', 'Eject', 'Reboot']);
  await expect(steps.locator('[aria-current="step"]')).toHaveText('Eject');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(status).toContainText('Saved, but not ejected');
  await expect(page.getByRole('dialog', { name: 'Deployed to duckyPad Pro' })).toContainText('Saved, but not ejected');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);
});

test('a script error stops Save and names its key; the fixed script saves', async ({ page }) => {
  await page.goto('/');
  const status = page.getByTestId('status');
  const question = page.getByRole('alertdialog');
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  for (const name of ['Open as Pro', 'Use on Pro']) await question.getByRole('button', { name }).click();
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  const script = page.getByRole('textbox', { name: 'On Press script' });
  await script.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('\nNOPE');
  await expect(scriptCheck(page)).toHaveText(/^Not valid \(line \d+\): Unknown command: NOPE$/);

  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(question).toContainText('Profile "Shortcuts", key 1:\nLine 2: NOPE\nUnknown command: NOPE');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(question).toContainText('Backup save failed');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(status).toContainText('Save FAILED!');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();

  await script.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.press('Shift+Home');
  await page.keyboard.press('Backspace');
  await page.keyboard.press('Backspace');
  await expect(script).toHaveText('CONTROL c');
  await expect(scriptCheck(page)).toHaveText('Valid');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await question.getByRole('button', { name: 'Save', exact: true }).click(); // the preview (F21)
  await expect(status).toContainText('Done!');
});

test('Connect stops with a message and loads nothing: old firmware, no drive, an empty HID reply, a pad it cannot open', async ({ page }) => {
  await page.goto('/');
  const question = page.getByRole('alertdialog');
  const empty = page.getByRole('region', { name: 'No duckyPad loaded' });
  const connect = async (setup: object) => {
    await page.evaluate((patch) => {
      window.__fakeCore!.connectSetup = { ...window.__fakeCore!.connectSetup, ...patch };
    }, setup);
    await page.getByRole('button', { name: 'Connect', exact: true }).click();
  };
  await expect(page.getByTestId('status')).toContainText('Not connected');

  await connect({ devices: [{ model: 'pro', serial: 'DP24-0001', firmware: '2.9.0' }] });
  await expect(question).toContainText('duckyPad firmware too old!');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect.poll(() => page.evaluate(() => window.__fakeCore!.opened)).toEqual(['link:firmware_guide']);
  await expect(empty).toBeVisible();

  await connect({ devices: [{ model: 'pro', serial: 'DP24-0001', firmware: '3.2.0' }], driveTimeout: true });
  await expect(question).toContainText("duckyPad didn't show up in time!");
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(empty).toBeVisible();

  await connect({ devices: [{ model: 'dp20', serial: 'DP20-0001', firmware: '3.1.0' }], dumpFails: true });
  await expect(question).toContainText('Empty HID response!');
  await question.getByRole('button', { name: 'OK' }).click();
  await expect(empty).toBeVisible();

  await connect({ devices: null });
  await expect(question).toContainText("duckyPad detected, but I couldn't talk to it!");
  await question.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByRole('note', { name: "duckyPad detected, but I couldn't talk to it!" })).toContainText('Unplug and replug it');
  await expect(empty).toBeVisible();
});
