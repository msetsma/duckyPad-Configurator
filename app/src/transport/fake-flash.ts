// The fake core's firmware update (F17, `flash_firmware`): the questions, progress lines and closing message of
// `core_process.firmware.flash_firmware` in their order. No device or network is reached. `FakeFlashSetup` holds
// how the flash would end.
import type { FlashFirmware, Question } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices'>) => Promise<unknown>;

export interface FakeFlashSetup {
  /** `done`: a Pro answers with the new firmware; `dp20`: the manual DFU steps; `stopped`: an error after the copy;
   * `refused`: a check refuses before any write. */
  outcome: 'done' | 'dp20' | 'stopped' | 'refused';
}

export const DEFAULT_FLASH: FakeFlashSetup = { outcome: 'done' };

export const FLASH_TITLE = 'Firmware update';
const FILE_TITLE = 'Select a firmware file';
const CONFIRM_TITLE = 'Update firmware';
const STEPS = [
  'duckyPad DP24-4F21: duckyPad Pro, firmware 3.2.0',
  'copy DPP_FW_3.3.6_1a2b3c4d.bin (1000000 bytes) to the root of E:\\',
  'wait up to 300 s: press any key on the duckyPad when it shows "Firmware Found"',
];

export interface FlashHost {
  setup(): FakeFlashSetup;
  ask: Ask;
  progress(text: string): void;
  /** The firmware label goes after a duckyPad answered with the new firmware. */
  forgetLabel(): void;
}

/** `flash_firmware`: the file question, the checks, the confirm, the steps and the closing message. */
export async function fakeFlash(host: FlashHost, command: FlashFirmware): Promise<void> {
  if (command.source === 'file' && !command.path) {
    const path = await host.ask({ kind: 'askopenfilename', title: FILE_TITLE, message: null });
    if (typeof path !== 'string' || !path) return;
    if ((await host.ask({ kind: 'askyesno_warning', title: 'Local firmware file', message: 'Flash it?' })) !== true) return;
  }
  const { outcome } = host.setup();
  if (outcome === 'refused')
    return void await host.ask({ kind: 'showerror', title: FLASH_TITLE, message: 'No duckyPad found.\n\nNothing was written.' });
  if (outcome === 'dp20')
    return void await host.ask({ kind: 'showinfo', title: FLASH_TITLE, message: 'The firmware file checked out. A duckyPad 2020 ' +
      'updates over USB DFU, which this app does not write: update it by hand.\n\n1. unplug the duckyPad 2020, hold its DFU button' });
  const confirm = 'Put firmware 3.3.6 on the duckyPad DP24-4F21, which runs 3.2.0?\n\nPress any key on the duckyPad at "Firmware Found".';
  if ((await host.ask({ kind: 'askyesno_warning', title: CONFIRM_TITLE, message: confirm })) !== true) return;
  for (const step of STEPS) host.progress(step);
  if (outcome === 'stopped')
    return void await host.ask({ kind: 'showerror', title: FLASH_TITLE, message: 'The duckyPad did not answer within 300 s.' });
  host.forgetLabel();
  await host.ask({ kind: 'showinfo', title: FLASH_TITLE, message: 'Done: the duckyPad runs 3.3.6.\n\nPress Connect to see its firmware here.' });
}
