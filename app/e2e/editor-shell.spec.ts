import { expect, type Page, test } from '@playwright/test';
import { openFolder, palette, profileTab, room, scriptCheck } from './helpers';

// F24 B2 (direction D): the new shell. The rooms rail; the navigator's header card; the editor area's preview tabs and
// split groups (Ctrl+\, up to three), where only the focused group edits; the Problems panel (Ctrl+Shift+M); the
// splitters, whose sizes are kept, and Settings "Reset pane sizes".

const tabs = (page: Page, group?: number) =>
  page.getByRole('tablist', { name: group === undefined ? 'Editor tabs' : `Editor group ${group} tabs` }).getByRole('tab');

test('the rail switches rooms, and the palette goes to them too', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const rail = page.getByRole('navigation', { name: 'Rooms' });
  await expect(rail.getByRole('button', { name: 'Edit profiles' })).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('complementary', { name: 'Navigator' })).toBeVisible();

  await room(page, 'Device');
  await expect(rail.getByRole('button', { name: 'Device' })).toHaveAttribute('aria-current', 'page');
  await expect(rail.getByRole('button', { name: 'Edit profiles' })).not.toHaveAttribute('aria-current');
  await expect(page.getByRole('heading', { name: 'Device', level: 1 })).toBeVisible();
  await expect(page.getByRole('complementary', { name: 'Navigator' })).toHaveCount(0);
  await room(page, 'Settings');
  await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible();
  await room(page, 'Edit profiles');
  await expect(profileTab(page, 'Shortcuts')).toHaveAttribute('aria-selected', 'true');

  await palette(page, 'device', /^Device/);
  await expect(page.getByRole('heading', { name: 'Device', level: 1 })).toBeVisible();
  await palette(page, 'edit profiles', /^Edit profiles/);
  await expect(page.getByRole('complementary', { name: 'Navigator' })).toBeVisible();
  // A key picked from the palette brings the Edit room back (the palette knows the keys of the profiles shown).
  await profileTab(page, 'Media').click();
  await profileTab(page, 'Shortcuts').click();
  await expect(profileTab(page, 'Shortcuts')).toHaveAttribute('aria-selected', 'true');
  await room(page, 'Settings');
  await palette(page, 'play', /^Play/);
  await expect(page.getByRole('button', { name: 'Key 1, Play' })).toHaveAttribute('aria-pressed', 'true');
});

test('the header card opens the user header in an editor tab', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const card = page.getByRole('button', { name: /^User header:/ });
  await expect(card).toHaveAttribute('aria-pressed', 'false');
  await card.click();
  await expect(card).toHaveAttribute('aria-pressed', 'true');
  await expect(tabs(page)).toHaveCount(1);
  await expect(tabs(page).first()).toContainText('User header');
  await expect(page.getByRole('textbox', { name: 'User header' })).toBeFocused();
  await expect(page.getByRole('group', { name: 'User header' }).getByRole('button', { name: 'Fetch latest standard library' })).toBeVisible();

  // A key opens beside it; the card shows it is no longer the focused tab.
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(tabs(page)).toHaveCount(2);
  await expect(card).toHaveAttribute('aria-pressed', 'false');
  await tabs(page).first().click();
  await expect(card).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('textbox', { name: 'User header' })).toBeVisible();
  // A click on the selected key on the pad shows its tab again; the palette opens the header too.
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(card).toHaveAttribute('aria-pressed', 'false');
  await palette(page, 'user header', /^Open the user header/);
  await expect(card).toHaveAttribute('aria-pressed', 'true');
});

test('a pick replaces the preview tab; a double-click keeps it', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(tabs(page)).toHaveCount(1);
  await expect(tabs(page).first()).toHaveClass(/\bpreview\b/);
  await expect(tabs(page).first()).toHaveAttribute('title', /preview: double-click to keep it/);

  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await expect(tabs(page)).toHaveCount(1);
  await expect(tabs(page).first()).toContainText('Key 2');

  await tabs(page).first().dblclick();
  await expect(tabs(page).first()).not.toHaveClass(/\bpreview\b/);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(tabs(page)).toHaveCount(2);
  await expect(tabs(page).nth(1)).toContainText('Copy');
  await expect(tabs(page).nth(1)).toHaveAttribute('aria-selected', 'true');

  // A click on a kept tab selects its key again.
  await tabs(page).first().click();
  await expect(page.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true');
  // Its close button closes it.
  await page.getByRole('button', { name: /^Close Copy, Shortcuts/ }).click();
  await expect(tabs(page)).toHaveCount(1);
});

test('Ctrl+\\ splits up to three groups; a group that is not focused looks the same, read-only, and a click focuses it', async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 }); // two groups wide enough to show the key options
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toBeFocused();
  await page.getByRole('button', { name: 'Key 2, empty' }).focus(); // out of the script box, whose keys are its own

  await page.keyboard.press('Control+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(2);
  const first = page.getByRole('region', { name: 'Editor group 1' });
  const second = page.getByRole('region', { name: 'Editor group 2' });
  await expect(tabs(page, 2)).toHaveCount(1);
  await expect(tabs(page, 2).first()).toContainText('Copy');
  // The focused group is the new one: group 1 shows its key read-only, from what the page saw last, with the same path
  // row, key strip and code editor (owner issue 3).
  const mirror = first.getByRole('textbox', { name: 'On Press script of Copy, not focused' });
  await expect(mirror).toHaveText('CONTROL c');
  await expect(mirror).toHaveAttribute('aria-readonly', 'true');
  await expect(first.getByRole('group', { name: 'Key Copy, not focused' }).getByRole('textbox', { name: 'Name of Copy' })).toHaveValue('Copy');
  await expect(first.getByRole('button', { name: 'On Press' })).toHaveAttribute('aria-pressed', 'true');
  await expect(second.getByRole('textbox', { name: 'On Press script' })).toBeVisible();

  // A key picked now opens in the focused group.
  await page.getByRole('button', { name: 'Key 1, Copy' }).focus();
  await page.keyboard.press('Control+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(3);
  // Owner round 2: up to four groups, as nested splits allow a 2x2 layout.
  await page.keyboard.press('Control+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(4);
  for (const group of [1, 2, 3, 4])
    await expect(page.getByRole('region', { name: `Editor group ${group}` }).getByRole('button', { name: 'Split editor', exact: true })).toBeDisabled();
  await page.keyboard.press('Control+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(4);
  await page.getByRole('region', { name: 'Editor group 4' }).getByRole('button', { name: 'Close Editor group 4' }).click();
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(3);

  await page.getByRole('region', { name: 'Editor group 3' }).getByRole('button', { name: 'Close Editor group 3' }).click();
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(2);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await expect(tabs(page, 2).filter({ hasText: 'Key 2' })).toHaveAttribute('aria-selected', 'true');
  await expect(tabs(page, 1)).toHaveCount(1);

  // A click in group 1 focuses it and selects its key on the pad.
  await mirror.click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
  await expect(first.getByRole('textbox', { name: 'On Press script' })).toBeVisible();
  // One click anywhere in group 2, here its path row, does the same once the pick's reply came (a press while a reply
  // is due is dropped, as every command then).
  const idle = page.getByRole('contentinfo').getByRole('button', { name: 'Open folder', exact: true });
  await expect(idle).toBeEnabled();
  await second.locator('.crumbs').click();
  await expect(page.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true');
  await expect(first.getByRole('textbox', { name: 'On Press script of Copy, not focused' })).toBeVisible();

  // Owner issue 4: Allow abort and Don't repeat in a group that is not focused focus it and apply there.
  await expect(idle).toBeEnabled();
  const abort = first.getByRole('switch', { name: 'Allow abort' });
  const was = await abort.getAttribute('aria-checked');
  await abort.click();
  await expect(page.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
  const live = first.getByRole('group', { name: 'Key' }).getByRole('switch', { name: 'Allow abort' });
  await expect(live).toHaveAttribute('aria-checked', was === 'true' ? 'false' : 'true');
  await second.getByRole('switch', { name: "Don't repeat" }).count().then((n) => expect(n).toBe(0)); // an empty slot has none
});

test('Problems opens with Ctrl+Shift+M and a click on a problem goes to it', async ({ page }) => {
  await page.goto('/');
  // Thirty profiles: Discord's key 1 fails its check.
  await page.evaluate(() => { window.__fakeCore!.profileCount = 30; });
  await openFolder(page);
  const problems = page.getByRole('region', { name: 'Problems' });
  const toggle = problems.getByRole('button', { name: /^Problems/ });
  const list = problems.getByRole('list', { name: 'Problem list' });
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(toggle).toHaveAccessibleName(/^Problems [1-9]/);

  await page.keyboard.press('Control+Shift+M');
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  // Another profile's problems show as its count; a click shows the profile.
  await list.getByRole('button', { name: /^Discord 1 problem/ }).click();
  await expect(profileTab(page, 'Discord')).toHaveAttribute('aria-selected', 'true');

  // The shown profile's failing key; a click opens it.
  await list.getByRole('button', { name: /Discord · Key 1/ }).click();
  await expect(page.getByRole('button', { name: /^Key 1, Copy/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(scriptCheck(page)).toHaveAttribute('data-error', '');
  // The open script's check, with its line: a click puts the cursor in the script.
  const row = list.getByRole('button', { name: /Open script/ });
  await expect(row).toBeVisible();
  await toggle.focus();
  await row.click();
  await expect(page.getByRole('textbox', { name: 'On Press script' })).toBeFocused();

  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(list).toHaveCount(0);
  await page.keyboard.press('Control+Shift+M');
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
});

test('the splitters keep their sizes across a reload, and Settings resets them', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  const nav = page.getByRole('separator', { name: 'Navigator width' });
  const list = page.getByRole('separator', { name: 'Profile list size' });
  await expect(nav).toHaveAttribute('aria-valuenow', '400');
  await expect(list).toHaveAttribute('aria-valuenow', '240');
  const width = await page.getByRole('complementary', { name: 'Navigator' }).evaluate((el) => el.getBoundingClientRect().width);

  await nav.focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowRight');
  await expect(nav).toHaveAttribute('aria-valuenow', '432');
  expect(await page.getByRole('complementary', { name: 'Navigator' }).evaluate((el) => el.getBoundingClientRect().width))
    .toBeCloseTo(width + 32, 0);
  // A drag moves the profile list's splitter.
  const box = (await list.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2 - 60, { steps: 5 });
  await page.mouse.up();
  await expect(list).toHaveAttribute('aria-valuenow', '180');
  await page.keyboard.press('Control+Shift+M');
  await expect(page.getByRole('separator', { name: 'Problems panel size' })).toHaveAttribute('aria-valuenow', '180');

  await page.reload();
  await expect(page.getByTestId('status')).toContainText('Not connected');
  await openFolder(page);
  await expect(nav).toHaveAttribute('aria-valuenow', '432');
  await expect(list).toHaveAttribute('aria-valuenow', '180');
  await expect(page.getByRole('region', { name: 'Problems' }).getByRole('button', { name: /^Problems/ }))
    .toHaveAttribute('aria-expanded', 'true');

  // A double-click resets one splitter.
  await list.dblclick();
  await expect(list).toHaveAttribute('aria-valuenow', '240');

  await room(page, 'Settings');
  const reset = page.getByRole('button', { name: 'Reset pane sizes' });
  await expect(reset).toBeEnabled();
  await reset.click();
  await expect(reset).toBeDisabled();
  await room(page, 'Edit profiles');
  await expect(nav).toHaveAttribute('aria-valuenow', '400');
  await expect(page.getByRole('region', { name: 'Problems' }).getByRole('button', { name: /^Problems/ }))
    .toHaveAttribute('aria-expanded', 'false');
});

// Ctrl+K right after an editor tab changes opens the palette at once, every time: the tab switch may send a command
// (the header's check as its tab closes, a select_key), and the palette opens while its reply is due.
test('Ctrl+K right after a tab switch opens the palette every time', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: /^User header:/ }).click();
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await tabs(page).last().dblclick();
  await expect(tabs(page)).toHaveCount(2);
  const dialog = page.getByRole('dialog', { name: 'Command palette' });
  for (let round = 0; round < 20; round++) {
    await tabs(page).nth(round % 2).click();
    await page.keyboard.press('ControlOrMeta+k');
    await expect(dialog.getByRole('combobox')).toBeFocused({ timeout: 2000 });
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
  }
});

// Owner issues 1 and 2: a tab dragged onto another group moves there (the palette's "Move editor into next group" does
// it from the keyboard); Ctrl+Shift+\ splits down, one group over the other.
test('a tab drags into another group, and Ctrl+Shift+\\ splits down', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await page.getByRole('button', { name: 'Key 2, empty' }).focus();
  await page.keyboard.press('Control+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(2);
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  await expect(tabs(page, 2)).toHaveCount(2); // a split's tab is kept, so the pick opens beside it
  const first = page.getByRole('region', { name: 'Editor group 1' });
  const second = page.getByRole('region', { name: 'Editor group 2' });
  const idle = page.getByRole('contentinfo').getByRole('button', { name: 'Open folder', exact: true });
  await expect(idle).toBeEnabled();

  await tabs(page, 2).filter({ hasText: 'Key 2' }).dragTo(first.getByRole('tablist'));
  await expect(tabs(page, 1).filter({ hasText: 'Key 2' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true');
  await expect(first).toHaveClass(/focused/);

  await expect(idle).toBeEnabled();
  await palette(page, 'move editor', /^Move editor into next group/);
  await expect(tabs(page, 2).filter({ hasText: 'Key 2' })).toHaveAttribute('aria-selected', 'true');
  await expect(second).toHaveClass(/focused/);

  await page.getByRole('button', { name: 'Close Editor group 2' }).click();
  await expect(page.getByRole('region', { name: 'Editor', exact: true })).toHaveCount(1);
  await page.getByRole('button', { name: 'Key 1, Copy' }).focus();
  await page.keyboard.press('Control+Shift+\\');
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(2);
  const top = (await first.boundingBox())!;
  const bottom = (await second.boundingBox())!;
  expect(bottom.y).toBeGreaterThanOrEqual(top.y + top.height - 1);
  expect(Math.abs(bottom.x - top.x)).toBeLessThan(1);
});

test('a split down inside a right split nests, and a tab dropped on a group edge splits there (owner 38-42)', async ({ page }) => {
  await page.goto('/');
  await openFolder(page);
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await page.getByRole('button', { name: 'Key 1, Copy' }).dblclick();
  const group = (n: number) => page.getByRole('region', { name: `Editor group ${n}` });
  await page.getByRole('region', { name: 'Editor', exact: true }).getByRole('button', { name: 'Split editor', exact: true }).click();
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(2);
  await group(2).getByRole('button', { name: 'Split editor down' }).click();
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(3);

  // Group 1 keeps the full height on the left; groups 2 and 3 stack in the right column.
  const [one, two, three] = await Promise.all([1, 2, 3].map(async (n) => (await group(n).boundingBox())!));
  expect(Math.abs(two.x - three.x)).toBeLessThan(1);
  expect(three.y).toBeGreaterThanOrEqual(two.y + two.height - 1);
  expect(two.x).toBeGreaterThanOrEqual(one.x + one.width - 1);
  expect(one.height).toBeGreaterThan(two.height + three.height - 4);

  // A tab dropped on the bottom edge of group 1 makes a new group under it.
  await page.getByRole('button', { name: 'Close Editor group 3' }).click();
  await page.getByRole('button', { name: 'Key 2, empty' }).click();
  const box = (await group(1).boundingBox())!;
  await tabs(page, 2).first().dragTo(group(1), { targetPosition: { x: box.width / 2, y: box.height - 8 } });
  await expect(page.getByRole('region', { name: /^Editor group \d$/ })).toHaveCount(3);
  const top = (await group(1).boundingBox())!;
  const boxes = await Promise.all([2, 3].map(async (n) => (await group(n).boundingBox())!));
  expect(boxes.some((below) => Math.abs(below.x - top.x) < 1 && below.y >= top.y + top.height - 1)).toBe(true);
});
