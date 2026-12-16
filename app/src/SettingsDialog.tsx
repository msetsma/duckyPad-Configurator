// Slice 4.10, the open part of 4.8 and F18 R10: the app settings. The theme (A3), the zoom (A4), the
// number of backups Save keeps (B23) and whether Save shows its preview first (F21). F8 S4: whether Deploy shows its
// preview first, and the profile library folder that holds the pad copies. The app menu opens it; the shortcut list is its own sheet (`ShortcutSheet.tsx`).
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import { BACKUP_KEEP_MAX, parseBackupKeep, type BackupKeep } from './backupKeep';
import { Toggle } from './ProfileSettings';
import type { LibraryRootSetting } from './libraryRoot';
import type { SavePreviewSetting } from './savePreview';
import { THEME_CHOICES, type ThemeChoice } from './theme';
import { ZOOM_STEPS, type Zoom } from './zoom';
import { Button } from './Button';

export interface SettingsProps {
  theme: ThemeChoice;
  onTheme: (choice: ThemeChoice) => void;
  zoom: Zoom;
  backupKeep: BackupKeep;
  savePreview: SavePreviewSetting;
  deployPreview: SavePreviewSetting;
  libraryRoot: LibraryRootSetting;
  /** A folder picker; null for Cancel. */
  chooseFolder: (title: string) => Promise<string | null>;
}

export function SettingsDialog({ theme, onTheme, zoom, backupKeep, savePreview, deployPreview, libraryRoot, chooseFolder, onClose }:
  SettingsProps & { onClose: () => void }) {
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
        <section aria-labelledby="settings-look">
          <h3 id="settings-look">Appearance</h3>
          <label className="theme-pick">
            Theme
            <select value={theme} onChange={(e) => onTheme(e.target.value as ThemeChoice)}>
              {THEME_CHOICES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <div className="zoom-row" role="group" aria-labelledby="settings-zoom">
            <span id="settings-zoom" className="theme-pick">Zoom</span>
            <Button icon="minus" aria-label="Zoom out" disabled={zoom.factor <= ZOOM_STEPS[0]} onClick={zoom.zoomOut} />
            <output aria-label="Zoom">{Math.round(zoom.factor * 100)} %</output>
            <Button icon="plus" aria-label="Zoom in" disabled={zoom.factor >= ZOOM_STEPS[ZOOM_STEPS.length - 1]}
              onClick={zoom.zoomIn} />
            <Button disabled={!zoom.chosen} onClick={zoom.reset}>Default</Button>
          </div>
        </section>
        <form onSubmit={(event) => { event.preventDefault(); commit(); }}>
          <h3>Backups</h3>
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
        <section aria-labelledby="settings-save">
          <h3 id="settings-save">Saving</h3>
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
        <section aria-labelledby="settings-library">
          <h3 id="settings-library">Profile library folder</h3>
          <div className="library-row">
            <code aria-label="Library folder">{libraryRoot.value ?? '...'}</code>
            <Button disabled={libraryRoot.value === null || libraryRoot.busy}
              onClick={() => void chooseFolder('Profile library folder').then((path) => { if (path) libraryRoot.choose(path); })}>
              Change...
            </Button>
            <Button disabled={!libraryRoot.chosen || libraryRoot.busy} onClick={() => libraryRoot.choose(null)}>Use ~/.duckypad_config</Button>
          </div>
          <p>Each duckyPad's copy lives here. Changing the folder moves and deletes nothing; the pad list shows that folder's copies.</p>
        </section>
        <div className="question-actions">
          <DialogClose render={<Button tier="primary" />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}
