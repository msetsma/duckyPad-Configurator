import { expect, test, type Locator, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// F24 D1: the task script. It drives each job of docs/ui-redesign/f24/jobs.md against the fake backend and counts
// what a user spends on it: clicks, key presses, and scrolls (a control whose centre was out of view when the user
// had to click it). It also times two latency probes in the page. Output: shots-out/tasks.md and shots-out/tasks.json.
// Run: `pnpm shots --tasks`. The counts must not change between two runs; the latencies vary a little.
// TASKS_DEBUG=1 logs each control that cost a scroll.
//
// A job counts from a stated start state; the setup before `meter.start()` is not counted. Each job names its
// controls by role and accessible name, so the script keeps working when a redesign moves them.
const OUT = join(import.meta.dirname, '..', 'shots-out');
// A 1080p screen, the app full screen and in half of it (owner decision 2026-12-15).
const SIZES = [{ width: 1920, height: 1080 }, { width: 960, height: 1080 }] as const;
const LATENCY_SAMPLES = 20;

type Size = (typeof SIZES)[number];

interface JobResult {
  readonly id: string;
  readonly size: string;
  readonly clicks: number;
  readonly keys: number;
  readonly scrolls: number;
  readonly note: string;
}

interface Latency {
  readonly probe: string;
  readonly medianMs: number;
  readonly p90Ms: number;
}

const results: JobResult[] = [];
const latencies: Latency[] = [];

/** Whether the centre of `el`, where a click lands, is on screen and hits `el` (no scroll and no cover in the way). */
function inView(locator: Locator): Promise<boolean> {
  return locator.evaluate((el) => {
    const r = el.getBoundingClientRect();
    const [x, y] = [(r.left + r.right) / 2, (r.top + r.bottom) / 2];
    if (x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight) return false;
    const hit = document.elementFromPoint(x, y);
    return !!hit && (hit === el || el.contains(hit));
  });
}

/** The lines of a CodeMirror editor and how many of them are wholly in view. */
function editorLines(editor: Locator): Promise<{ total: number; visible: number }> {
  return editor.evaluate((el) => {
    const lines = [...el.querySelectorAll('.cm-line')];
    const inView = (line: Element) => {
      const r = line.getBoundingClientRect();
      let top = 0;
      let bottom = window.innerHeight;
      for (let a = line.parentElement; a; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.overflowY === 'visible') continue;
        const c = a.getBoundingClientRect();
        top = Math.max(top, c.top);
        bottom = Math.min(bottom, c.bottom);
      }
      return r.top >= top - 1 && r.bottom <= bottom + 1;
    };
    return { total: lines.length, visible: lines.filter(inView).length };
  });
}

/** Counts the input a job spends. A control out of view costs one scroll before its click. */
class Meter {
  private clicks = 0;
  private keys = 0;
  private scrolls = 0;
  private counting = false;

  constructor(private readonly page: Page) {}

  start(): void {
    this.counting = true;
  }

  async click(target: Locator): Promise<void> {
    await target.waitFor({ state: 'visible' });
    if (this.counting && !(await inView(target))) {
      this.scrolls += 1;
      if (process.env.TASKS_DEBUG) console.log('scroll for', target.toString());
      await target.scrollIntoViewIfNeeded();
    }
    await target.click();
    if (this.counting) this.clicks += 1;
  }

  /** A drag from `from` to `to` counts as one click: one press, move and release. */
  async drag(from: Locator, to: Locator): Promise<void> {
    for (const target of [from, to]) {
      await target.waitFor({ state: 'visible' });
      if (this.counting && !(await inView(target))) {
        this.scrolls += 1;
        await target.scrollIntoViewIfNeeded();
      }
    }
    await from.dragTo(to);
    if (this.counting) this.clicks += 1;
  }

  /** One key press per combination, as `Control+End`. */
  async press(combo: string): Promise<void> {
    await this.page.keyboard.press(combo);
    if (this.counting) this.keys += 1;
  }

  /** One key press per character; a line break is Enter. */
  async type(text: string): Promise<void> {
    await this.page.keyboard.type(text);
    if (this.counting) this.keys += text.length;
  }

  /** Click a text box, select its text and type over it. */
  async replace(box: Locator, text: string): Promise<void> {
    await this.click(box);
    await this.press('ControlOrMeta+a');
    await this.type(text);
  }

  record(id: string, size: Size, note = ''): void {
    results.push({ id, size: `${size.width}x${size.height}`, clicks: this.clicks, keys: this.keys, scrolls: this.scrolls, note });
  }
}

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const pressScript = (page: Page) => page.getByRole('textbox', { name: 'On Press script' });

async function launch(page: Page, size: Size): Promise<void> {
  await page.setViewportSize(size);
  await page.goto('/');
  await expect(page.getByTestId('status')).toContainText('Not connected');
}

/** Setup, not counted: open the fake folder as a Pro, `profiles` profiles in it. */
async function openFolder(page: Page, profiles = 2): Promise<void> {
  await page.evaluate((count) => { window.__fakeCore!.profileCount = count; }, profiles);
  await button(page, 'Open folder').click();
  const question = page.getByRole('alertdialog');
  await question.getByRole('button', { name: 'Open as Pro' }).click();
  await question.getByRole('button', { name: 'Use on Pro' }).click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  await expect(button(page, 'Open folder')).toBeEnabled();
}

/** Setup, not counted: Connect the fake Pro, so its pad copy opens (F8); the keys show and Deploy is on. */
async function connectPad(page: Page): Promise<void> {
  await button(page, 'Connect').click();
  await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
  await expect(button(page, 'Deploy')).toBeEnabled();
}

/** Setup, not counted: J1 on the pad copy, key 1's script gets a line. */
async function editKeyOne(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Key 1, Copy' }).click();
  await pressScript(page).click();
  await page.keyboard.press('ControlOrMeta+End');
  await page.keyboard.type('\nMK_MUTE');
  await expect(page.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeVisible();
}

/** Put the cursor at the end of the On Press script and add a line. */
async function appendLine(meter: Meter, page: Page, line: string): Promise<void> {
  await meter.click(pressScript(page));
  await meter.press('ControlOrMeta+End');
  await meter.type(`\n${line}`);
  await expect(pressScript(page)).toContainText(line);
}

type Job = (page: Page, meter: Meter, size: Size) => Promise<void>;

// The jobs, in the rank order of jobs.md. Each starts from launch; its setup comment names the start state.
const JOBS: Record<string, Job> = {
  // Start: folder open on Shortcuts, no key selected. Done: key 1's On Press script has a new line.
  async 'J1 edit a key script'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Key 1, Copy'));
    await appendLine(meter, page, 'MK_MUTE');
    meter.record('J1 edit a key script', size);
  },
  // Start: J1 done on the pad copy (F8). Done: the status says Done! Save writes the copy: no preview.
  async 'J2 save the change'(page, meter, size) {
    await connectPad(page);
    await editKeyOne(page);
    meter.start();
    await meter.click(button(page, 'Save'));
    await expect(page.getByTestId('status')).toContainText('Done!');
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    meter.record('J2 save the change', size);
  },
  // Start: folder open on Shortcuts. Done: key 1 of Media has a new line.
  async 'J3 edit a key in another profile'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(page.getByRole('tab', { name: 'Media', exact: true }));
    await meter.click(button(page, 'Key 1, Play'));
    await appendLine(meter, page, 'MK_MUTE');
    meter.record('J3 edit a key in another profile', size);
  },
  // Start: folder open on Shortcuts, key 1 holds a 30-line script, key 2 selected. Done: key 1 selected.
  // The note gives the script lines in view with no scroll.
  async 'J4 read a 30-line script'(page, meter, size) {
    await openFolder(page);
    await button(page, 'Key 1, Copy').click();
    await pressScript(page).click();
    await page.keyboard.press('ControlOrMeta+End');
    for (let line = 2; line <= 30; line += 1) await page.keyboard.type(`\nSTRING line ${line}`);
    await expect(pressScript(page)).toContainText('STRING line 30');
    await button(page, 'Key 2, empty').click();
    meter.start();
    await meter.click(button(page, 'Key 1, Copy'));
    await expect(pressScript(page)).toContainText('STRING line 30');
    const lines = await editorLines(pressScript(page));
    expect(lines.total).toBe(30);
    meter.record('J4 read a 30-line script', size, `${lines.visible} of 30 lines in view`);
  },
  // Start: folder open on Shortcuts. Done: key 1 reads Paste on the pad.
  async 'J5 rename a key'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Key 1, Copy'));
    await meter.replace(page.getByRole('textbox', { name: 'Key name', exact: true }), 'Paste');
    await meter.press('Enter');
    await expect(button(page, 'Key 1, Paste')).toBeVisible();
    meter.record('J5 rename a key', size);
  },
  // Start: folder open on Shortcuts. Done: encoder 1 turn right is named Vol+ and types MK_VOLUP.
  async 'J6 set a knob action'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(page.getByRole('button', { name: /^Encoder 1 turn right/ }));
    await meter.replace(page.getByRole('textbox', { name: 'Key name', exact: true }), 'Vol+');
    await meter.click(pressScript(page));
    await meter.type('MK_VOLUP');
    await expect(pressScript(page)).toContainText('MK_VOLUP');
    meter.record('J6 set a knob action', size);
  },
  // Start: folder open on Shortcuts. Done: the action builder put MK_MUTE after key 1's script.
  async 'J7 add an action with the builder'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Key 1, Copy'));
    const builder = page.getByRole('region', { name: 'Action builder' });
    await meter.click(builder.getByRole('button', { name: 'Media key' }));
    await meter.click(builder.getByRole('button', { name: 'Mute' }));
    await meter.click(builder.getByRole('button', { name: 'Add to On Press' }));
    await expect(pressScript(page)).toContainText('MK_MUTE');
    meter.record('J7 add an action with the builder', size);
  },
  // Start: folder open on Shortcuts, key 1 of Media has a script error. Done: the check says Code seems OK.
  async 'J8 find and fix a script error'(page, meter, size) {
    await openFolder(page);
    await page.getByRole('tab', { name: 'Media', exact: true }).click();
    await button(page, 'Key 1, Play').click();
    await pressScript(page).click();
    await page.keyboard.press('ControlOrMeta+End');
    await page.keyboard.type('\nNOPE');
    await expect(page.getByRole('region', { name: 'Script' }).getByRole('status')).toHaveText('Unknown command: NOPE');
    await page.getByRole('tab', { name: 'Shortcuts', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Shortcuts', exact: true })).toBeVisible();
    meter.start();
    await meter.click(page.getByRole('tab', { name: 'Media', exact: true }));
    await meter.click(button(page, 'Key 1, Play'));
    await meter.click(pressScript(page));
    await meter.press('ControlOrMeta+End');
    await meter.press('Shift+Home');
    await meter.press('Backspace');
    await meter.press('Backspace');
    await expect(page.getByRole('region', { name: 'Script' }).getByRole('status')).toHaveText('Code seems OK...');
    meter.record('J8 find and fix a script error', size);
  },
  // Start: folder open on Shortcuts. Done: key 1 of Shortcuts is in the empty key 3 of Media.
  async 'J9 copy a key to another profile'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Key 1, Copy'));
    await meter.click(button(page, 'Copy key'));
    await meter.click(page.getByRole('tab', { name: 'Media', exact: true }));
    await meter.click(button(page, 'Key 3, empty'));
    await meter.click(button(page, 'Paste key'));
    await expect(button(page, 'Key 3, Copy')).toBeVisible();
    meter.record('J9 copy a key to another profile', size);
  },
  // Start: folder open, 30 profiles, Shortcuts selected. Done: the user has seen what each assigned key and knob of
  // Discord does. Today a slot shows its script only once clicked, so each assigned slot costs a click.
  async 'J10 read what a profile does'(page, meter, size) {
    await openFolder(page, 30);
    meter.start();
    await meter.click(page.getByRole('tab', { name: 'Discord', exact: true }));
    await expect(page.getByRole('heading', { name: 'Discord', exact: true })).toBeVisible();
    const assigned = page.getByRole('main').getByRole('button', { name: /^(Key|Encoder|Module) .*, (?!empty$)/ });
    let shown = 0;
    for (const slot of await assigned.all()) {
      await meter.click(slot);
      await expect(pressScript(page)).toBeVisible();
      shown += 1;
    }
    meter.record('J10 read what a profile does', size, `${shown} assigned slots`);
  },
  // Start: folder open, 30 profiles, Shortcuts selected. Done: Zoom is the open profile.
  async 'J11 pick a profile among 30'(page, meter, size) {
    await openFolder(page, 30);
    meter.start();
    await meter.click(page.getByRole('searchbox', { name: 'Filter profiles' }));
    await meter.type('zoom');
    await meter.click(page.getByRole('tab', { name: 'Zoom', exact: true }));
    await expect(page.getByRole('heading', { name: 'Zoom', exact: true })).toBeVisible();
    meter.record('J11 pick a profile among 30', size);
  },
  // Start: folder open on Shortcuts. Done: a new profile named Games is open.
  async 'J12 add a profile'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'New profile'));
    await meter.type('Games');
    await meter.press('Enter');
    await expect(page.getByRole('heading', { name: 'Games', exact: true })).toBeVisible();
    meter.record('J12 add a profile', size);
  },
  // Start: launch, a Pro plugged in. Done: its keys are on screen.
  async 'J13 connect the pad'(page, meter, size) {
    await page.evaluate(() => {
      window.__fakeCore!.connectSetup = {
        devices: [{ model: 'pro', serial: 'DP24-0001', firmware: '3.2.0' }], fwUpdate: 'up_to_date', driveTimeout: false, dumpFails: false,
      };
    });
    meter.start();
    await meter.click(page.getByRole('button', { name: /^Connect/ }).first());
    await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
    meter.record('J13 connect the pad', size);
  },
  // Start: folder open. Done: the backups folder was opened.
  async 'J14 open the backups'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'More'));
    await meter.click(page.getByRole('menuitem', { name: 'Backups' }));
    await meter.click(page.getByRole('alertdialog').getByRole('button', { name: 'OK' }));
    await expect.poll(() => page.evaluate(() => window.__fakeCore!.opened)).toContain('folder:backups');
    meter.record('J14 open the backups', size);
  },
  // Start: folder open on Shortcuts. Done: key 1 (Copy) sits in the empty slot 6.
  async 'J15 move a key by drag'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.drag(button(page, 'Key 1, Copy'), button(page, 'Key 6, empty'));
    await expect(button(page, 'Key 6, Copy')).toBeVisible();
    meter.record('J15 move a key by drag', size);
  },
  // Start: folder open. Done: the user header has a new line and passes the check.
  async 'J16 edit the user header'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Edit headers'));
    const header = page.getByRole('dialog', { name: 'Edit Headers' });
    await expect(header.getByRole('textbox', { name: 'User header' })).toBeFocused();
    await meter.type('REM shared');
    await expect(header.getByRole('status')).toHaveText('Code seems OK...');
    await meter.press('Escape');
    await expect(header).toBeHidden();
    meter.record('J16 edit the user header', size);
  },
  // Start: folder open on Shortcuts, no key selected. Done: a new background colour and Dim unused keys off.
  async 'J17 set profile colour and options'(page, meter, size) {
    await openFolder(page);
    meter.start();
    await meter.click(button(page, 'Background color'));
    const picker = page.getByRole('dialog', { name: 'Background color for Shortcuts profile' });
    await meter.replace(picker.getByRole('textbox', { name: 'Hex color' }), '#fafafa');
    await meter.click(picker.getByRole('button', { name: 'Apply' }));
    await expect(picker).toHaveCount(0);
    const dim = page.getByRole('checkbox', { name: 'Dim unused keys' });
    await meter.click(dim);
    await expect(dim).not.toBeChecked();
    meter.record('J17 set profile colour and options', size);
  },
  // Start: a Pro connected. Done: the firmware update asks its first question. The job stops there: nothing is flashed.
  async 'J18 start a firmware update'(page, meter, size) {
    await page.evaluate(() => {
      window.__fakeCore!.connectSetup = {
        devices: [{ model: 'pro', serial: 'DP24-0001', firmware: '3.2.0' }], fwUpdate: 'update_available', driveTimeout: false, dumpFails: false,
      };
    });
    await button(page, 'Connect').click();
    await expect(page.getByRole('list', { name: 'Keys', exact: true })).toBeVisible();
    meter.start();
    await meter.click(button(page, 'Update firmware'));
    await expect(page.getByRole('alertdialog').or(page.getByRole('dialog'))).toBeVisible();
    meter.record('J18 start a firmware update', size);
  },
  // Start: J2 done, the pad connected (F8). Done: the Deploy line says "On the pad".
  async 'J19 deploy the saved copy'(page, meter, size) {
    await connectPad(page);
    await editKeyOne(page);
    await button(page, 'Save').click();
    await expect(page.getByText(/^Not deployed/)).toBeVisible();
    meter.start();
    await meter.click(button(page, 'Deploy'));
    await meter.click(page.getByRole('alertdialog', { name: 'Deploy these changes?' }).getByRole('button', { name: 'Deploy', exact: true }));
    await expect(page.getByText('On the pad', { exact: true })).toBeVisible();
    meter.record('J19 deploy the saved copy', size);
  },
};

/** Milliseconds from a click on `from` until `ready` holds and a frame has painted, measured in the page. */
async function timeClick(page: Page, from: Locator, ready: string, arg: string): Promise<number> {
  const handle = await from.elementHandle();
  return page.evaluate(async ([el, test, value]) => {
    const done = new Function('value', `return (${test})(value);`) as (v: string) => boolean;
    const t0 = performance.now();
    (el as HTMLElement).click();
    for (;;) {
      await new Promise((resolve) => requestAnimationFrame(resolve));
      if (done(value)) break;
      if (performance.now() - t0 > 5000) throw new Error('latency probe timed out');
    }
    await new Promise((resolve) => requestAnimationFrame(resolve));
    return performance.now() - t0;
  }, [handle, ready, arg] as const);
}

function summary(probe: string, samples: readonly number[]): Latency {
  const sorted = [...samples].sort((a, b) => a - b);
  const at = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
  return { probe, medianMs: Math.round(at(0.5) * 10) / 10, p90Ms: Math.round(at(0.9) * 10) / 10 };
}

// The editor accepts input: the On Press box is editable and shows the key's script.
const EDITOR_READY = `(text) => { const box = document.querySelector('[aria-label="On Press script"]');
  return !!box && box.getAttribute('contenteditable') === 'true' && box.textContent.includes(text); }`;
// The pad is drawn: the pad's heading names the profile and its key 1 carries the profile's label.
const PAD_READY = `(label) => { const [name, key] = label.split('|');
  const heading = [...document.querySelectorAll('main h2')].some((h) => h.textContent === name);
  return heading && !!document.querySelector('[aria-label="Key 1, ' + key + '"]'); }`;

function writeReport(): void {
  mkdirSync(OUT, { recursive: true });
  writeFileSync(join(OUT, 'tasks.json'), `${JSON.stringify({ jobs: results, latency: latencies }, null, 2)}\n`);
  const rows = results.map((r) => `| ${r.id} | ${r.size} | ${r.clicks} | ${r.keys} | ${r.scrolls} | ${r.note} |`);
  const lat = latencies.map((l) => `| ${l.probe} | ${l.medianMs} | ${l.p90Ms} |`);
  writeFileSync(join(OUT, 'tasks.md'), [
    '# Task script results', '',
    '| Job | Window | Clicks | Key presses | Scrolls | Note |', '|---|---|---|---|---|---|', ...rows, '',
    `Latency, ${LATENCY_SAMPLES} samples each, ${SIZES[0].width}x${SIZES[0].height}:`, '',
    '| Probe | Median ms | p90 ms |', '|---|---|---|', ...lat, '',
  ].join('\n'));
}

test.describe.configure({ mode: 'serial' });
test.afterAll(writeReport);

for (const size of SIZES) {
  for (const [name, job] of Object.entries(JOBS)) {
    test(`${name} @${size.width}x${size.height}`, async ({ page }) => {
      await launch(page, size);
      await job(page, new Meter(page), size);
    });
  }
}

test('latency: key to editor, profile to pad', async ({ page }) => {
  await launch(page, SIZES[0]);
  await openFolder(page);
  const keySamples: number[] = [];
  for (let i = 0; i < LATENCY_SAMPLES; i += 1) {
    await button(page, 'Key 2, empty').click();
    await expect(page.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true');
    keySamples.push(await timeClick(page, button(page, 'Key 1, Copy'), EDITOR_READY, 'CONTROL c'));
  }
  latencies.push(summary('click a key until its editor accepts input', keySamples));
  const profileSamples: number[] = [];
  for (let i = 0; i < LATENCY_SAMPLES; i += 1) {
    const [to, key] = i % 2 === 0 ? ['Media', 'Play'] : ['Shortcuts', 'Copy'];
    await expect(button(page, 'Open folder')).toBeEnabled();
    profileSamples.push(await timeClick(page, page.getByRole('tab', { name: to, exact: true }), PAD_READY, `${to}|${key}`));
  }
  latencies.push(summary('click a profile until its pad is drawn', profileSamples));
});
