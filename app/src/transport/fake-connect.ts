// The fake core's Connect (slice 4.9): the questions and status lines of `connect_flow.connect_button_click`
// in their order, after the flush and the unsaved question (`fake.ts`). No device is reached. `FakeConnectSetup`
// holds what the scan, the firmware check, the Pro's drive and the 2020's SD dump would answer.
import type { ConnectHint, DeviceChoice, FirmwareUpdate, Question } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'> & Partial<Pick<Question, 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>>) => Promise<unknown>;

export interface FakeDevice {
  model: 'pro' | 'dp20' | 'unknown';
  serial: string;
  firmware: string;
}

/** What the fake scan finds; tests set it, and so can a browser (`window.__fakeCore.connectSetup`). */
export interface FakeConnectSetup {
  /** The duckyPads the scan finds; null: one was found but could not be opened (B17, C4). */
  devices: readonly FakeDevice[] | null;
  /** The firmware check's result for every duckyPad (D8). */
  fwUpdate: 'up_to_date' | 'update_available' | 'unknown';
  /** The Pro's drive never shows up (C10). */
  driveTimeout: boolean;
  /** The 2020's SD dump gets an empty reply (C12). */
  dumpFails: boolean;
}

export const DEFAULT_CONNECT: FakeConnectSetup = {
  devices: [{ model: 'pro', serial: 'DP24-4F21', firmware: '3.2.0' }],
  fwUpdate: 'up_to_date',
  driveTimeout: false,
  dumpFails: false,
};

export const FW_UNKNOWN: FirmwareUpdate = { text: 'Firmware: Unknown', update_available: false };
export const PRO_DRIVE = 'E:\\';
export const HID_MIRROR = '/appdata/hid_dump';

export interface ConnectHost {
  setup(): FakeConnectSetup;
  ask: Ask;
  status(text: string): void;
  progress(text: string): void;
  /** Connect's local-folder fallback: the folder and the two model questions, then the load. */
  openFolder(): Promise<void>;
  /** The edit controls off before the device's load (`ui_reset`); a failed load keeps them off (DV-15). */
  reset(): void;
  /** The device's profiles are the target now, with its firmware label. */
  load(device: FakeDevice, root: string, label: FirmwareUpdate): Promise<void>;
  /** A page the gate opened: the firmware guide or the app's releases. */
  opened(link: string): void;
  /** What the scan found, as `State.connect_hint`. */
  hint(hint: ConnectHint | null): void;
}

// `connect_prompts.scan_hint` on Windows; the question adds the folder offer.
const NOT_FOUND_HINT: ConnectHint = {
  title: 'duckyPad not found!',
  text: '* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n* Try Another Cable\n\n* Try an USB Hub',
};
const SCAN_FAILED_HINT: ConnectHint = {
  title: "duckyPad detected, but I couldn't talk to it!",
  text: '* Close other apps using duckyPad\n\n* Unplug and replug it\n\n* Try another USB port',
};
const STORAGE_TIMEOUT_TEXT = "duckyPad didn't show up in time!\n\nTry pressing the connect button again.";
const EMPTY_HID_TEXT = 'Empty HID response!\n\nTry a different USB Port\nOr a USB Hub';
const MODEL_NAMES = { pro: 'duckyPad Pro', dp20: 'duckyPad(2020)', unknown: 'Unknown' } as const;
const WINDOW = ['3.0.0', '3.10.0'] as const;

/** `ui_text.dp_info_str` and the picker's columns of one scanned duckyPad. */
export function deviceChoice(device: FakeDevice): DeviceChoice {
  return { model: MODEL_NAMES[device.model], serial: device.serial, firmware: device.firmware };
}

function versionKey(version: string): number {
  return version.split('.').reduce((key, part) => key * 1000 + Number.parseInt(part, 10), 0);
}

/** `update_label.fw_update_label` for the setup's check result. */
function fwLabel(device: FakeDevice, result: FakeConnectSetup['fwUpdate']): FirmwareUpdate {
  if (result === 'up_to_date') return { text: `Firmware (${device.firmware}): Up to date`, update_available: false };
  if (result === 'update_available') return { text: `Firmware (${device.firmware}): Update available! Click me!`, update_available: true };
  return FW_UNKNOWN;
}

/** `fw_gate.is_dp_fw_valid`, and the core's message for a model it does not know (DV-9); true lets Connect go on. */
async function gate(host: ConnectHost, device: FakeDevice): Promise<boolean> {
  if (device.model === 'unknown') {
    await host.ask({ kind: 'showerror', title: 'Unknown duckyPad', message: `This duckyPad reports a model this app does not know ` +
      `(firmware ${device.firmware}).\n\nConnect stopped and loaded nothing. A newer version of this app may support it.` });
    return false;
  }
  const version = versionKey(device.firmware);
  const old = version < versionKey(WINDOW[0]);
  if (!old && version <= versionKey(WINDOW[1])) return true;
  const supported = `Current: ${device.firmware}\nSupported: Between ${WINDOW[0]} and ${WINDOW[1]}.`;
  const message = old ? `duckyPad firmware too old!\n\n${supported}\n\nSee how to update it?`
    : `duckyPad firmware too new!\n\n${supported}\n\nSee how to update this app?`;
  if ((await host.ask({ kind: 'askokcancel', title: 'Info', message })) === true) host.opened(old ? 'firmware_guide' : 'releases');
  return false;
}

/** `_connect_and_load` after the unsaved question: scan, pick, gate, then the Pro's drive or the 2020's dump. */
export async function fakeConnect(host: ConnectHost): Promise<void> {
  const setup = host.setup();
  const { devices } = setup;
  if (devices === null || devices.length === 0) {
    const hint = devices === null ? SCAN_FAILED_HINT : NOT_FOUND_HINT;
    host.hint(hint);
    const message = `${hint.title}\n\n${hint.text}\n\nOr open a local folder.`;
    if ((await host.ask({ kind: 'askokcancel', title: 'Info', message })) === true) await host.openFolder();
    return;
  }
  host.hint(null);
  let device = devices[0];
  if (devices.length > 1) {
    const choices = devices.map((d) => {
      const row = deviceChoice(d);
      return ` ${row.model.padEnd(18)}${row.serial.padEnd(12)}${row.firmware}`;
    });
    const row = await host.ask({ kind: 'pick_device', title: 'Select a duckyPad', message: null, choices, devices: devices.map(deviceChoice) });
    if (typeof row !== 'number' || !devices[row]) return;
    device = devices[row];
  }
  if (!(await gate(host, device))) return;
  host.reset();
  const label = fwLabel(device, setup.fwUpdate);
  if (device.model === 'pro') {
    for (let left = 19; left > 17; left--) host.status(`duckyPad detected! Waiting for storage... ${left}`);
    host.status('');
    if (setup.driveTimeout) return void await host.ask({ kind: 'showinfo', title: 'Oops', message: STORAGE_TIMEOUT_TEXT });
    await host.load(device, PRO_DRIVE, label);
    host.status(`Selected: ${PRO_DRIVE}`);
    return;
  }
  for (const file of ['profile_info.txt', 'profile_Shortcuts/config.txt', 'profile_Media/config.txt']) host.progress(`Loading /${file}`);
  if (setup.dumpFails) return void await host.ask({ kind: 'showerror', title: 'Error', message: EMPTY_HID_TEXT });
  await host.load(device, HID_MIRROR, label);
  host.status(`Selected: ${HID_MIRROR}`);
}
