// F24 B3 (direction D): the Device room. Pads, their copies on this computer, Connect, firmware, backups and the
// profile library folder. Nothing here edits a profile. Each button runs its page command (`commands.ts`).
import type { PageCommand } from '../commands';
import { ConnectButton, FirmwareUpdateButtons } from '../DeviceControls';
import type { Command, Reply, State } from '../generated/core-protocol';
import { GitSyncSection } from '../GitSync';
import { PadList } from '../PadCopies';
import { Button } from '../Button';
import { CommandButton } from './CommandButton';

interface DeviceRoomProps {
  state: State | null;
  busy: boolean;
  pending: boolean;
  commands: readonly PageCommand[];
  send: (command: Command) => Promise<Reply | null>;
  /** A folder picker the page opens, starting in `directory`; null for Cancel. */
  chooseFolder: (title: string, directory?: string) => Promise<string | null>;
  libraryFolder: string | null;
}

export function DeviceRoom({ state, busy, pending, commands, send, chooseFolder, libraryFolder }: DeviceRoomProps) {
  const locked = !state || busy || pending;
  const button = (id: string, label?: string) => <CommandButton commands={commands} id={id} label={label} />;
  async function openBackup(backups: string): Promise<void> {
    const path = await chooseFolder('Open a backup', backups);
    if (path) await send({ name: 'open_folder', path });
  }
  return (
    <main className="room" aria-labelledby="device-room-title">
      <h1 id="device-room-title">Device</h1>
      <p className="lead">Your duckyPad: its connection, its copies on this computer, firmware, backups and the folder that
        holds the copies. Nothing here edits a profile. How the app looks and saves is in Settings.</p>

      <section aria-labelledby="device-pads">
        <h2 id="device-pads">Pad copies</h2>
        <p className="room-note">Save writes the copy on this computer; Deploy writes the duckyPad.</p>
        {state && state.pad_copies.length > 0
          ? <PadList state={state} locked={locked} send={send} />
          : <p className="room-note">No pad copies yet. Connect a duckyPad to make one, or make an empty one for a Pro or a 2020
            with New pad copy.</p>}
        <div className="room-actions">
          {button('new_pad_copy')}
          {button('rename_pad_copy')}
        </div>
      </section>

      <section aria-labelledby="device-connect">
        <h2 id="device-connect">Connection</h2>
        <div className="setting">
          <span className="what">duckyPad<small>{state?.pad_connected ? 'Connected' : 'Not connected'}</small></span>
          <ConnectButton state={state} busy={busy} pending={pending} send={send} again />
        </div>
        <div className="setting">
          <span className="what">A profile folder<small>Edit profiles in any folder, without a pad copy</small></span>
          <CommandButton commands={commands} id="open_folder" icon="folder" />
        </div>
      </section>

      <GitSyncSection state={state} commands={commands} />

      <section aria-labelledby="device-firmware">
        <h2 id="device-firmware">Firmware</h2>
        <div className="setting">
          <span className="what">{state?.fw_update.text ?? 'Firmware'}<small>Update to the newest official release, or flash a file</small></span>
          {button('firmware_page', 'Firmware page')}
          <FirmwareUpdateButtons state={state} busy={busy} pending={pending} send={send} />
        </div>
      </section>

      <section aria-labelledby="device-backups">
        <h2 id="device-backups">Backups</h2>
        <div className="setting">
          <span className="what">Backups<small>Save keeps a backup of what it replaced</small></span>
          {button('backups', 'Open backups folder')}
          <Button disabled={locked} onClick={() => state && void openBackup(state.backups_dir)}>Open a backup...</Button>
        </div>
      </section>

      <section aria-labelledby="device-library">
        <h2 id="device-library">Profile library folder</h2>
        <div className="setting">
          <span className="what">Each duckyPad's copy lives here<small><code aria-label="Library folder">{libraryFolder ?? '...'}</code></small></span>
          {button('library_folder', 'Change...')}
          {button('library_default', 'Use ~/.duckypad_config')}
        </div>
      </section>

      <section aria-labelledby="device-transfer">
        <h2 id="device-transfer">Import and export</h2>
        <div className="setting">
          <span className="what">Profiles<small>Bring a profile in from a folder, or write profiles out</small></span>
          {button('import')}
          {button('export')}
        </div>
      </section>
    </main>
  );
}
