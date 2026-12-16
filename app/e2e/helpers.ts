import { expect, type Locator, type Page } from '@playwright/test';

// Steps the specs share against the fake core (`src/transport/fake.ts`), for the F24 B2 screen: the rooms rail, the
// navigator (header card, profile list, pad) and the editor area (editor tabs, path row, key strip, script, Problems).

/** Open folder, answered "Open as Pro" and "Use on Pro" (or "Use on 2020"); returns once the page may send again. */
export async function openFolder(page: Page, pro = true): Promise<void> {
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  const question = page.getByRole('alertdialog');
  for (const [text, name] of [['made from', 'Open as Pro'], ['use this backup on', pro ? 'Use on Pro' : 'Use on 2020']] as const) {
    await expect(question).toContainText(text);
    await question.getByRole('button', { name }).click();
  }
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  // The keys show before Open folder ends; until it ends the page sends nothing, so a key press would be lost.
  await expect(page.getByRole('button', { name: 'Open folder', exact: true })).toBeEnabled();
}

/** The commands named `name` that the page sent to the fake core, in order. */
export function sent(page: Page, name: string): Promise<unknown[]> {
  return page.evaluate((wanted) => window.__fakeCore!.sent
    .flatMap((msg) => (msg.type === 'cmd' && msg.command.name === wanted ? [msg.command] : [])), name);
}

/** A profile's tab in the navigator's list (an editor tab's name holds the profile's name too). */
export const profileTab = (page: Page, name: string): Locator =>
  page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab', { name, exact: true });

/** The profile names in list order (a row also shows its key count and marks, so its text is more than the name). */
export const profileNames = (page: Page): Locator =>
  page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab').locator('.name');

/** The script check, in the Problems panel's bar. */
export const scriptCheck = (page: Page): Locator => page.getByRole('region', { name: 'Problems' }).getByRole('status');

/** Runs `item` of the key strip's menu. */
export async function keyMenu(page: Page, item: string): Promise<void> {
  await page.getByRole('button', { name: 'Key menu' }).click();
  await page.getByRole('menuitem', { name: item, exact: true }).click();
}

/** Opens the shown profile's settings from the path row; the profile button is there while a key is shown. */
export async function profileSettings(page: Page, profile: string): Promise<Locator> {
  await page.getByRole('main').getByRole('button', { name: profile, exact: true }).click();
  const dialog = page.getByRole('dialog', { name: `${profile}: profile settings` });
  await expect(dialog).toBeVisible();
  return dialog;
}

/** Goes to a room of the rail: 'Edit profiles', 'Device' or 'Settings'. */
export async function room(page: Page, name: 'Edit profiles' | 'Device' | 'Settings'): Promise<void> {
  await page.getByRole('navigation', { name: 'Rooms' }).getByRole('button', { name: new RegExp(`^${name}`) }).click();
}

/**
 * Runs the command palette's first entry that matches `text`, once it is `entry`. Ctrl+K does nothing while a reply is
 * due, and the status bar's Open folder is off meanwhile. Right after an editor tab changes the key press can still be
 * dropped (the header tab's check goes out as it closes), so it is pressed again until the palette opens.
 */
export async function palette(page: Page, text: string, entry: RegExp): Promise<void> {
  const dialog = page.getByRole('dialog', { name: 'Command palette' });
  await expect(async () => {
    await expect(page.getByRole('contentinfo').getByRole('button', { name: 'Open folder', exact: true })).toBeEnabled();
    if (!(await dialog.count())) await page.keyboard.press('ControlOrMeta+k');
    await expect(dialog.getByRole('combobox')).toBeFocused({ timeout: 1000 });
  }).toPass();
  await page.keyboard.type(text);
  await expect(dialog.getByRole('option').first()).toHaveAccessibleName(entry);
  await page.keyboard.press('Enter');
  await expect(dialog).toHaveCount(0);
}
