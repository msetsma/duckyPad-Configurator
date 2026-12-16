// Slice 4.9: Connect (C1) and the firmware update label (D8). The core runs the scan, the picker, the firmware
// gate and the load (`connect`), and asks every question; the page sends the command and shows the state.
import { Button as UiButton } from '@ui-sdk/react/button';
import { Button } from './Button';
import { CONNECT_KEYS } from './shortcuts';
import { padConnected } from './status';
import type { Command, Reply, State } from './generated/core-protocol';

interface DeviceControlsProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/**
 * Connect: on once the core is ready (A8), off while an operation runs or a reply is due. Owner issues 15 and 16:
 * while the open pad copy's duckyPad is connected (`State.pad_connected`) it reads Connected and is off; a Deploy that
 * no longer finds the pad, or opening another copy or folder, turns it on again. `again` (the Device room) keeps it on
 * then as Connect again, to read the pad anew or pick another one, as Ctrl+Shift+K and the palette do.
 */
export function ConnectButton({ state, busy, pending, send, again = false }: DeviceControlsProps & { again?: boolean }) {
  const connected = padConnected(state);
  const shut = connected && !again;
  const label = busy && state?.operation === 'connect' ? 'Connecting...' : !connected ? 'Connect' : again ? 'Connect again' : 'Connected';
  return (
    <UiButton render={<Button icon={shut ? 'check' : 'plug'} className={shut ? 'connected' : undefined} />}
      focusableWhenDisabled={pending || shut} disabled={!state || busy || pending || shut}
      title={shut ? `${state!.pad_copy!.pad_name} is connected. Connect again is in the Device room (Ctrl+Shift+K).`
        : connected ? 'Read the duckyPad again, or pick another one (Ctrl+Shift+K)' : 'Connect a duckyPad (Ctrl+Shift+K)'}
      aria-keyshortcuts={CONNECT_KEYS} onClick={() => void send({ name: 'connect' })}>
      {label}
    </UiButton>
  );
}

/**
 * The connected duckyPad's firmware label, as the core words it ("Firmware: Unknown" without one). When it offers an
 * update it is a link to the model's update page, which the core opens (`open_link` `firmware_update`).
 */
export function FirmwareLabel({ state, busy, pending, send }: DeviceControlsProps) {
  const label = state?.fw_update;
  if (!label) return null;
  if (!label.update_available) return <span className="fw-label">{label.text}</span>;
  return (
    <button type="button" className="fw-label update" disabled={busy || pending}
      onClick={() => void send({ name: 'open_link', link: 'firmware_update' })}>{label.text}</button>
  );
}

/**
 * F17: put firmware on the duckyPad (`flash_firmware`): the newest official release, or a file the core asks for. The
 * core runs every check and asks every question, the last one "Update firmware" before it writes; its steps show
 * in the status line, and one message says how it ended. On whenever the page is idle, also before a Connect, so
 * a duckyPad whose firmware the app refuses can be updated. After it changed the connected duckyPad, the core
 * turns Save and the edits off (`State.editable`) until the next Connect. Like Connect, a button keeps the focus
 * while a reply is due.
 */
export function FirmwareUpdateButtons({ state, busy, pending, send }: DeviceControlsProps) {
  const off = !state || busy || pending;
  const running = busy && state?.operation === 'flash_firmware';
  return (
    <span className="fw-actions">
      <UiButton render={<Button tier="quiet" className="link-btn" />} focusableWhenDisabled={pending} disabled={off}
        title="Download the newest official firmware and put it on the duckyPad"
        onClick={() => void send({ name: 'flash_firmware', source: 'latest' })}>
        {running ? 'Updating firmware...' : 'Update firmware'}
      </UiButton>
      <UiButton render={<Button tier="quiet" className="link-btn" />} focusableWhenDisabled={pending} disabled={off}
        title="Put a firmware file on the duckyPad" onClick={() => void send({ name: 'flash_firmware', source: 'file' })}>
        Flash a file...
      </UiButton>
    </span>
  );
}
