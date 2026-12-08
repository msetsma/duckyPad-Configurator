// Slice 4.9: Connect (C1) and the firmware update label (D8). The core runs the scan, the picker, the firmware
// gate and the load (`connect`), and asks every question; the page sends the command and shows the state.
import { Button } from '@ui-sdk/react/button';
import type { Command, Reply, State } from './generated/core-protocol';

interface DeviceControlsProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/** Connect: on once the core is ready (A8), off while an operation runs or a reply is due. */
export function ConnectButton({ state, busy, pending, send }: DeviceControlsProps) {
  return (
    <Button className="btn" focusableWhenDisabled={pending} disabled={!state || busy || pending} aria-keyshortcuts="Control+K Meta+K"
      onClick={() => void send({ name: 'connect' })}>
      {busy && state?.operation === 'connect' ? 'Connecting...' : 'Connect'}
    </Button>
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
