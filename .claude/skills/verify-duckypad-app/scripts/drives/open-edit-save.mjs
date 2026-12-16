// Feature `folder-open-edit-save` (features/open-edit-save.md): open the seed 2020 tree as a local folder,
// change key 1's script, Save, and prove the new text reached the folder on disk with a backup beside it.
//   node .claude/skills/verify-duckypad-app/scripts/dpv.mjs drive .claude/skills/verify-duckypad-app/scripts/drives/open-edit-save.mjs
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export default async function (ctx) {
  const { page, expect, run, step } = ctx;
  const root = join(run.seed, 'dp20_typical');
  const keyFile = join(root, 'profile_Default', 'key1.txt');
  const status = page.getByTestId('status');
  const question = page.getByRole('alertdialog');
  const marker = `STRING verified ${Date.now()}`;

  step(`before: key1.txt = ${JSON.stringify(readFileSync(keyFile, 'utf8'))}`);
  await ctx.shot('01-empty');

  step(`Open folder -> ${root}`);
  ctx.pick(root);
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  for (const [text, name] of [['made from', 'Open as 2020'], ['use this backup on', 'Use on 2020']]) {
    await expect(question).toContainText(text);
    step(`question "${text}": ${name}`);
    await question.getByRole('button', { name }).click();
  }
  await expect(status).toContainText('Local folder (duckyPad 2020)');
  await expect(page.getByRole('heading', { name: 'Default', exact: true })).toBeVisible();
  await ctx.shot('02-opened');

  step('select key 1, edit its On Press script');
  await page.getByRole('button', { name: /^Key 1,/ }).click();
  // F24: picking a key opens it in the editor with the cursor at the end of its script (J1); no tab to choose.
  const script = page.getByRole('region', { name: 'Script' });
  const press = script.getByRole('textbox', { name: 'On Press script' });
  await expect(press).toHaveText('STRING key 1');
  await expect(press).toBeFocused();
  await page.keyboard.type(`\n${marker}`);
  await expect(page.getByRole('region', { name: 'Problems' }).getByRole('status')).toHaveText('Code seems OK...');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
  await ctx.shot('03-edited');

  step('Save (Ctrl+S)');
  const backupsBefore = existsSync(join(run.appData, 'profile_backups')) ? readdirSync(join(run.appData, 'profile_backups')) : [];
  await page.keyboard.press('Control+s');
  // A folder Save shows the Save preview (F21) while "Show Save preview" is on, the default.
  const preview = page.getByRole('alertdialog').filter({ hasText: /Save these changes|Changed profiles/ });
  await preview.waitFor({ timeout: 10_000 }).then(async () => {
    await ctx.aria('04-save-preview', preview);
    step('Save preview shown: Save');
    await preview.getByRole('button', { name: 'Save', exact: true }).click();
  }, () => step('no Save preview'));
  await expect(status).toContainText('Done!', { timeout: 60_000 });
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toHaveCount(0);
  await ctx.shot('05-saved');
  await ctx.aria('05-saved', page.locator('body'));

  // Side effects, read from disk, not from the page.
  const after = readFileSync(keyFile, 'utf8');
  step(`after: key1.txt = ${JSON.stringify(after)}`);
  if (!after.includes(marker)) throw new Error('key1.txt on disk lacks the typed line');
  if (!existsSync(join(root, 'profile_Default', 'key1.dsb'))) throw new Error('Save wrote no key1.dsb');
  const backups = readdirSync(join(run.appData, 'profile_backups')).filter((n) => !backupsBefore.includes(n));
  step(`new backups: ${backups.join(', ')}`);
  if (!backups.some((n) => n.startsWith('duckyPad_backup_'))) throw new Error('Save made no model backup');
  ctx.keep('saved-profile_Default', join(root, 'profile_Default'));
  const lines = ctx.protocol().filter((l) => /"name":"(open_folder|save)"|"type":"question"/.test(l));
  step(`protocol: ${lines.length} open_folder/save/question lines in logs/app.log`);
}
