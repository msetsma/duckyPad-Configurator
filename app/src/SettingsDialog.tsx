// Slice 4.10 and the open part of 4.8: the app settings that are not the theme. The zoom (A4), the
// number of backups Save keeps (B23) and the keyboard shortcut list (A18).
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import { BACKUP_KEEP_MAX, parseBackupKeep, type BackupKeep } from './backupKeep';
import { SHORTCUT_LIST } from './shortcuts';
import { ZOOM_STEPS, type Zoom } from './zoom';

/** macOS names the shortcut key Cmd. */
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

interface SettingsProps {
  zoom: Zoom;
  backupKeep: BackupKeep;
}

/** The top bar's Settings button and its dialog. */
export function SettingsDialog({ zoom, backupKeep }: SettingsProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn" onClick={() => setOpen(true)}>Settings</button>
      {open && <SettingsContent zoom={zoom} backupKeep={backupKeep} onClose={() => setOpen(false)} />}
    </>
  );
}

function SettingsContent({ zoom, backupKeep, onClose }: SettingsProps & { onClose: () => void }) {
  const [draft, setDraft] = useState(backupKeep.value === null ? '' : String(backupKeep.value));
  const keep = parseBackupKeep(draft);
  // The count goes to the core on Enter and when the box loses the focus (the Close button takes it). Escape
  // drops the draft, as it cancels elsewhere: a lower count makes the next Save delete backups. A draft that is
  // no whole number from 1 changes nothing. The box is off during an operation, since a running Save prunes
  // with the count it started with.
  const commit = () => {
    if (keep !== null && keep !== backupKeep.value) backupKeep.choose(keep);
  };
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question settings">
        <DialogTitle>Settings</DialogTitle>
        <section aria-labelledby="settings-zoom">
          <h3 id="settings-zoom">Zoom</h3>
          <div className="zoom-row">
            <button type="button" className="btn" aria-label="Zoom out" disabled={zoom.factor <= ZOOM_STEPS[0]}
              onClick={zoom.zoomOut}>−</button>
            <output aria-label="Zoom">{Math.round(zoom.factor * 100)} %</output>
            <button type="button" className="btn" aria-label="Zoom in" disabled={zoom.factor >= ZOOM_STEPS[ZOOM_STEPS.length - 1]}
              onClick={zoom.zoomIn}>+</button>
            <button type="button" className="btn" disabled={!zoom.chosen} onClick={zoom.reset}>Default</button>
          </div>
          <p>The default is DUCKYPAD_UI_SCALE when it is set, else 100 %.</p>
        </section>
        <form onSubmit={(event) => { event.preventDefault(); commit(); }}>
          <label className="profile-name">
            Backups to keep
            <Input name="backup-keep" inputMode="numeric" value={draft} onValueChange={setDraft} onBlur={commit}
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
        <section aria-labelledby="settings-keys">
          <h3 id="settings-keys">Keyboard shortcuts</h3>
          <dl className="shortcut-list">
            {SHORTCUT_LIST.map(([keys, action]) => (
              <div key={keys}>
                <dt>{MAC ? keys.replaceAll('Ctrl', 'Cmd') : keys}</dt>
                <dd>{action}</dd>
              </div>
            ))}
          </dl>
        </section>
        <div className="question-actions">
          <DialogClose type="button" className="btn primary">Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}
