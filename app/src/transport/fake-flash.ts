// The fake core's firmware update (F17, `flash_firmware`): the questions, progress lines and closing message of
// `core_process.firmware.flash_firmware` in their order. No device or network is reached. `FakeFlashSetup` holds
// how the flash would end.
import type { FlashFirmware, Question } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>) => Promise<unknown>;

export interface FakeFlashSetup {
  /** `done`: a Pro answers with the new firmware; `dp20`: the manual DFU steps; `stopped`: an error after the copy;
   * `refused`: the scan finds no duckyPad, a check that refuses before any question or write. */
  outcome: 'done' | 'dp20' | 'stopped' | 'refused';
  /** The file is older than the pad's firmware: the core asks "Older firmware" (for a 2020 too). */
  older?: boolean;
}

export const DEFAULT_FLASH: FakeFlashSetup = { outcome: 'done' };

export const FLASH_TITLE = 'Firmware update';
const FILE_TITLE = 'Select a firmware file';
const CONFIRM_TITLE = 'Update firmware';
export const UNSAVED_TITLE = 'Unsaved changes';
const UNSAVED_TEXT = 'Some changes are not saved. After a firmware update, Save is off until you press Connect, ' +
  'which loads the duckyPad again and replaces them.\n\nUpdate the firmware without saving?';
// F8: a pad copy with unsaved edits is open (owner decision 2026-12-16; `firmware.COPY_UNSAVED_TEXT`).
export const COPY_UNSAVED_TEXT = 'Some changes are not saved.\n\nUpdate the firmware without saving?';
export const RECONNECT_TEXT = 'Save is off until you press Connect again.';
const STEPS = [
  'duckyPad DP24-4F21: duckyPad Pro, firmware 3.2.0',
  'copy DPP_FW_3.3.6_1a2b3c4d.bin (1000000 bytes) to the root of E:\\',
  'wait up to 300 s: press any key on the duckyPad when it shows "Firmware Found"',
];

export interface FlashHost {
  setup(): FakeFlashSetup;
  ask: Ask;
  progress(text: string): void;
  /** A duckyPad is connected (a Pro's drive or a 2020's HID mirror): the flash targets it. */
  connected(): boolean;
  unsaved(): boolean;
  /** A pad copy is open (F8): the flash asks about its unsaved edits too, though it leaves the copy as it is. */
  copyOpen(): boolean;
  /** The copy to the pad's card started: its firmware label goes, and Save is off when it is the connected one. */
  changed(): void;
}

const yes = async (host: FlashHost, title: string, message: string) =>
  (await host.ask({ kind: 'askyesno_warning', title, message })) === true;

/** The checks and the questions that guard the pad, in the core's order; false when one refused. */
async function guarded(host: FlashHost, setup: FakeFlashSetup, local: boolean): Promise<boolean> {
  if (setup.outcome === 'refused') {
    const where = host.connected() ? 'The connected duckyPad Pro DP24-4F21 was not found. Plug it in, or press Connect to ' +
      'pick another duckyPad.' : 'No duckyPad found. Plug in the duckyPad to update, or Connect it first.';
    await host.ask({ kind: 'showerror', title: FLASH_TITLE, message: `${where}\n\nNothing was written.` });
    return false;
  }
  // Every question is asked, so the log lists them all; any No refuses.
  const answers = [];
  if (local) answers.push(await yes(host, 'Local firmware file', 'DPP_FW_3.3.6_1a2b3c4d.bin is a local file, not an ' +
    'official release. A firmware that does not start needs the manual recovery in docs/firmware-update.md. Flash it?'));
  if (setup.older) answers.push(await yes(host, 'Older firmware', 'The duckyPad runs 3.3.6; the file is 3.2.0. Flash it anyway?'));
  return answers.every(Boolean);
}

/** `flash_firmware` after the flush: the file question, the checks, the questions, the steps and the closing message. */
export async function fakeFlash(host: FlashHost, command: FlashFirmware): Promise<void> {
  if (command.source === 'file' && !command.path) {
    const path = await host.ask({ kind: 'askopenfilename', title: FILE_TITLE, message: null });
    if (typeof path !== 'string' || !path) return;
  }
  const setup = host.setup();
  if (!(await guarded(host, setup, command.source === 'file'))) return;
  if (setup.outcome === 'dp20')
    return void await host.ask({ kind: 'showinfo', title: FLASH_TITLE, message: 'The firmware file checked out. A duckyPad 2020 ' +
      'updates over USB DFU, which this app does not write: update it by hand.\n\n1. unplug the duckyPad 2020, hold its DFU button' });
  const connected = host.connected();
  const unsavedText = host.copyOpen() ? COPY_UNSAVED_TEXT : connected ? UNSAVED_TEXT : null;
  if (unsavedText && host.unsaved() && !(await yes(host, UNSAVED_TITLE, unsavedText))) return;
  const confirm = 'Put firmware 3.3.6 on the duckyPad DP24-4F21, which runs 3.2.0?\n\nPress any key on the duckyPad at "Firmware Found".';
  if (!(await yes(host, CONFIRM_TITLE, confirm))) return;
  host.progress(STEPS[0]);
  host.progress(STEPS[1]);
  host.changed();
  host.progress(STEPS[2]);
  if (setup.outcome === 'stopped') {
    const after = connected ? `\n\n${RECONNECT_TEXT}` : '';
    return void await host.ask({ kind: 'showerror', title: FLASH_TITLE, message: `The duckyPad did not answer within 300 s.${after}` });
  }
  const after = connected ? ` ${RECONNECT_TEXT}` : '';
  await host.ask({ kind: 'showinfo', title: FLASH_TITLE, message: `Done: the duckyPad runs 3.3.6.\n\nPress Connect to see its firmware here.${after}` });
}
