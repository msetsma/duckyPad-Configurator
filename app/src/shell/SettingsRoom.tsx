// F24 B3 (direction D): the Settings room, from slice 4.10, the open part of 4.8 and F18 R10. The theme and light or
// dark (A3, F24 B1), the zoom (A4), the pane sizes (F24 B2), the number of backups Save keeps (B23), whether Save
// and Deploy show their previews first (F21, F8 S4), and the help: the links, the shortcut sheet, the logs and the app update.
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import { BACKUP_KEEP_MAX, parseBackupKeep, type BackupKeep } from '../backupKeep';
import type { PageCommand } from '../commands';
import { Toggle } from '../ProfileSettings';
import type { SavePreviewSetting } from '../savePreview';
import type { ModuleStrip } from '../moduleStrip';
import { SchemePicker, ThemePicker } from '../LookSettings';
import type { Look } from '../theme';
import { ZOOM_STEPS, type Zoom } from '../zoom';
import { Button } from '../Button';
import { CommandButton } from './CommandButton';
import type { Panes } from './panes';

export interface SettingsProps {
  look: Look;
  zoom: Zoom;
  backupKeep: BackupKeep;
  savePreview: SavePreviewSetting;
  deployPreview: SavePreviewSetting;
  panes: Panes;
  /** Owner issue 5: whether the pad shows the expansion module strip. */
  modules: ModuleStrip;
  /** The page's commands, for the help links, the shortcut sheet, the logs and the app update. */
  commands: readonly PageCommand[];
}

const HELP = ['user_manual', 'autoswitcher', 'discord', 'troubleshooting', 'store', 'duckypad_pro'];

export function SettingsRoom({ look, zoom, backupKeep, savePreview, deployPreview, panes, modules, commands }:
  SettingsProps) {
  const [draft, setDraft] = useState(backupKeep.value === null ? '' : String(backupKeep.value));
  const keep = parseBackupKeep(draft);
  // The count goes to the core on Enter and when the box loses the focus (leaving the room takes it). Escape
  // puts back the count the core has, as it cancels elsewhere: a lower count makes the next Save delete backups. A draft that is
  // no whole number from 1 changes nothing. The box is off during an operation, since a running Save prunes
  // with the count it started with.
  const commit = () => {
    if (keep !== null && keep !== backupKeep.value) backupKeep.choose(keep);
  };
  return (
    <main className="room settings" aria-labelledby="settings-room-title">
        <h1 id="settings-room-title">Settings</h1>
        {/* Owner round 2, item 49: this room is the app; Device is the pad. Each lead says which is which. */}
        <p className="lead">This app on this computer: its look, its panes and how Save and Deploy behave. Nothing here
          changes your duckyPad. The pad itself (connection, pad copies, firmware, backups to open) is in Device.</p>
        <section aria-labelledby="settings-look">
          <h2 id="settings-look">Appearance</h2>
          <ThemePicker look={look} />
          <SchemePicker look={look} />
          <div className="zoom-row" role="group" aria-labelledby="settings-zoom">
            <span id="settings-zoom" className="theme-pick">Zoom</span>
            <Button icon="minus" aria-label="Zoom out" disabled={zoom.factor <= ZOOM_STEPS[0]} onClick={zoom.zoomOut} />
            <output aria-label="Zoom">{Math.round(zoom.factor * 100)} %</output>
            <Button icon="plus" aria-label="Zoom in" disabled={zoom.factor >= ZOOM_STEPS[ZOOM_STEPS.length - 1]}
              onClick={zoom.zoomIn} />
            <Button disabled={!zoom.chosen} onClick={zoom.reset}>Default</Button>
          </div>
          <div className="setting">
            <span className="what">Pane sizes<small>The pad column, the profile list and the Problems panel</small></span>
            <Button disabled={!panes.changed} onClick={() => panes.reset()}>Reset pane sizes</Button>
          </div>
          <div className="setting">
            <Toggle readOnly={false} label="Show expansion module strip"
              hint="The duckyPad Pro's module channels under the pad; turn off when no module is plugged in"
              checked={modules.shown} onChange={modules.choose} />
          </div>
        </section>
        <form onSubmit={(event) => { event.preventDefault(); commit(); }}>
          <h2>Backup cleanup</h2>
          <label className="profile-name">
            Backups to keep
            <Input name="backup-keep" inputMode="numeric" value={draft} onValueChange={setDraft} onBlur={commit}
              onKeyDown={(event) => {
                if (event.key !== 'Escape') return;
                event.preventDefault();
                setDraft(backupKeep.value === null ? '' : String(backupKeep.value));
              }}
              disabled={backupKeep.value === null || backupKeep.busy} aria-describedby="backup-keep-hint" />
          </label>
          <p id="backup-keep-hint" aria-live="polite">
            {backupKeep.busy
              ? 'Wait for the running operation to end, then change the count.'
              : keep === null
              ? `Enter a whole number from 1 to ${BACKUP_KEEP_MAX}.`
              : 'After each Save, older backups are deleted. The newest 5 of each duckyPad model and the backups in use always stay.'}
          </p>
        </form>
        <section aria-labelledby="settings-save">
          <h2 id="settings-save">Saving</h2>
          <Toggle label="Show Deploy preview" checked={deployPreview.value ?? true} readOnly={false}
            disabled={deployPreview.value === null || deployPreview.busy} onChange={deployPreview.choose}
            hint={deployPreview.busy
              ? 'Wait for the running operation to end, then change it.'
              : 'Before Deploy writes the duckyPad, list the profiles it adds, changes and removes, and wait for Deploy or Cancel. '
                + 'It always shows when the duckyPad was changed since your last Deploy.'} />
          <Toggle label="Show Save preview" checked={savePreview.value ?? true} readOnly={false}
            disabled={savePreview.value === null || savePreview.busy} onChange={savePreview.choose}
            hint={savePreview.busy
              ? 'Wait for the running operation to end, then change it.'
              : 'Before Save writes a folder opened with Open folder, list the profiles it adds, changes and removes, and wait '
                + 'for Save or Cancel. Save into a pad copy has no preview.'} />
        </section>
        <section aria-labelledby="settings-help">
          <h2 id="settings-help">Help</h2>
          <div className="room-actions">
            {HELP.map((id) => <CommandButton key={id} commands={commands} id={id} />)}
          </div>
          <div className="room-actions">
            <CommandButton commands={commands} id="shortcuts" />
            <CommandButton commands={commands} id="logs" label="Open logs folder" />
            <CommandButton commands={commands} id="app_update" />
          </div>
        </section>
    </main>
  );
}
