// Slice 4.7 and F18 R10, the app menu: Import, Export, the backups and log folders, the stdlib fetch, the links,
// the app update notice, the shortcut sheet and Settings. Each group is one block below; a new entry joins its group.
// F2 6.1: the update notice offers to install the release the core found (AppUpdateDialog).
// The core opens every page and folder (`open_link`, `open_app_folder`), so the shell needs no opener.
import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Checkbox, CheckboxIndicator } from '@ui-sdk/react/checkbox';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '@ui-sdk/react/menu';
import { useEffect, useRef, useState } from 'react';
import { AppUpdateDialog } from './AppUpdateDialog';
import type { Command, OpenLink, Reply, State } from './generated/core-protocol';
import { Button } from './Button';
import { SettingsDialog, type SettingsProps } from './SettingsDialog';
import { ShortcutSheet, useSheetKey } from './ShortcutSheet';

/** The resource links (A9 to A13) and the 2020's duckyPad Pro link (G13), in menu order. */
export const RESOURCE_LINKS: readonly [OpenLink['link'], string][] = [
  ['user_manual', 'User Manual'],
  ['autoswitcher', 'Profile Autoswitcher'],
  ['discord', 'Discord Chatroom'],
  ['troubleshooting', 'Troubleshooting'],
  ['store', 'Accessories & Upgrades'],
  ['duckypad_pro', 'Check out duckyPad Pro'],
];

export const EXPORT_LOCATION = 'Export Location';

/** The dialog the menu has open; one at a time. */
type MenuDialog = 'export' | 'shortcuts' | 'settings' | { update: string } | null;

interface MoreMenuProps {
  state: State;
  disabled: boolean;
  /** Blocks the fetch result while a core question or an operation holds the page. */
  blocked: boolean;
  send: (command: Command) => Promise<Reply | null>;
  chooseFolder: (title: string) => Promise<string | null>;
  /** The core's newest state; after a reply it holds the state that reply caused (client rule 4). */
  latest: () => State | null;
  settings: SettingsProps;
  /** Download release `tag`, then close the app to install it (the shell's updater). */
  installUpdate: (tag: string) => Promise<void>;
}

export function MoreMenu({ state, disabled, blocked, send, chooseFolder, latest, settings, installUpdate }: MoreMenuProps) {
  const [dialog, setDialog] = useState<MenuDialog>(null);
  const close = () => setDialog(null);
  useSheetKey(!disabled, () => setDialog('shortcuts'));
  const fetchResult = useFetchResult(state);
  const update = state.app_update;
  const fetching = !!state.stdlib_fetch?.running;
  const canTransfer = state.editable;

  async function importProfile(): Promise<void> {
    const before = state.profile_names.length;
    const reply = await send({ name: 'import_profile' });
    const after = reply?.ok ? latest()?.profile_names : null;
    // PR-19 (owner 6.4): select the imported profile, which the core adds at the end.
    if (after && after.length === before + 1) await send({ name: 'select_profile', index: after.length - 1 });
  }

  return (
    <>
      <Menu>
        <MenuTrigger render={<Button />} className="more-trigger" focusableWhenDisabled={disabled} disabled={disabled}
          aria-label={update?.update_available ? 'More (app update available)' : 'More'}>
          More{update?.update_available && <span className="update-dot" aria-hidden="true" />}
        </MenuTrigger>
        <MenuContent className="profile-menu more-menu">
          <MenuItem disabled={!canTransfer} onSelect={() => void importProfile()}>Import profile...</MenuItem>
          <MenuItem disabled={!canTransfer || state.profile_names.length === 0} onSelect={() => setDialog('export')}>Export profiles...</MenuItem>
          <MenuItem onSelect={() => void send({ name: 'open_app_folder', folder: 'backups' })}>Backups</MenuItem>
          <MenuItem onSelect={() => void send({ name: 'open_app_folder', folder: 'logs' })}>Logs</MenuItem>
          <MenuSeparator className="menu-separator" />
          <MenuItem disabled={fetching} onSelect={() => { fetchResult.expect(); void send({ name: 'fetch_stdlib' }); }}>
            {fetching ? 'Fetching standard library...' : 'Fetch latest standard library'}
          </MenuItem>
          <MenuItem onSelect={() => void send({ name: 'open_link', link: 'stdlib_docs' })}>Standard library docs</MenuItem>
          <MenuSeparator className="menu-separator" />
          {RESOURCE_LINKS.map(([link, label]) => (
            <MenuItem key={link} onSelect={() => void send({ name: 'open_link', link })}>{label}</MenuItem>
          ))}
          {update && (
            <>
              <MenuSeparator className="menu-separator" />
              <MenuItem className={update.update_available ? 'app-update available' : 'app-update'} disabled={!update.update_available}
                onSelect={() => update.tag ? setDialog({ update: update.tag }) : void send({ name: 'open_link', link: 'releases' })}>{update.text}</MenuItem>
            </>
          )}
          <MenuSeparator className="menu-separator" />
          <MenuItem onSelect={() => setDialog('shortcuts')}>Keyboard shortcuts</MenuItem>
          <MenuItem onSelect={() => setDialog('settings')}>Settings...</MenuItem>
        </MenuContent>
      </Menu>
      {dialog === 'export' && (
        <ExportDialog names={state.profile_names} chooseFolder={chooseFolder} onClose={close}
          onExport={(profiles, folder) => void send({ name: 'export_profiles', profiles, folder })} />
      )}
      {dialog === 'shortcuts' && <ShortcutSheet onClose={close} />}
      {dialog === 'settings' && <SettingsDialog {...settings} onClose={close} />}
      {typeof dialog === 'object' && dialog !== null && (
        <AppUpdateDialog tag={dialog.update} busy={!!state.operation} install={installUpdate}
          openReleases={() => void send({ name: 'open_link', link: 'releases' })} onClose={close} />
      )}
      {fetchResult.result && !blocked && (
        <FetchResultDialog result={fetchResult.result} onAnswer={(see) => {
          fetchResult.clear();
          if (see) void send({ name: 'open_app_folder', folder: 'stdlib' });
        }} />
      )}
    </>
  );
}

/** The export picker (I5, I10) and its folder dialog (I6): Cancel in the folder dialog keeps the picker open. */
function ExportDialog({ names, chooseFolder, onClose, onExport }: {
  names: readonly string[];
  chooseFolder: (title: string) => Promise<string | null>;
  onClose: () => void;
  onExport: (profiles: number[], folder: string) => void;
}) {
  const [picked, setPicked] = useState<ReadonlySet<number>>(new Set());
  const [choosing, setChoosing] = useState(false);
  const toggle = (row: number, on: boolean) => setPicked((old) => {
    const next = new Set(old);
    if (on) next.add(row);
    else next.delete(row);
    return next;
  });

  async function select(): Promise<void> {
    if (picked.size === 0) return; // Select with nothing picked does nothing
    setChoosing(true);
    const folder = await chooseFolder(EXPORT_LOCATION);
    setChoosing(false);
    if (!folder) return;
    onClose();
    onExport([...picked].sort((a, b) => a - b), folder);
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !choosing) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question export-picker">
        <DialogTitle>Select-a-Profile</DialogTitle>
        <div className="export-rows" role="group" aria-label="Profiles to export">
          {names.map((name, row) => (
            <label key={row} className="setting-toggle">
              <Checkbox checked={picked.has(row)} onCheckedChange={(next) => toggle(row, next === true)}>
                <CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator>
              </Checkbox>
              {name}
            </label>
          ))}
        </div>
        <div className="question-actions">
          <Button disabled={choosing}
            onClick={() => setPicked(picked.size === names.length ? new Set() : new Set(names.keys()))}>
            {picked.size === names.length ? 'Select none' : 'Select all'}
          </Button>
          <DialogClose render={<Button />} disabled={choosing}>Cancel</DialogClose>
          <Button tier="primary" disabled={choosing} onClick={() => void select()}>Select</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** "Fetch result: <result>  See fetched file?" (H9), once per "Fetch Latest" this page started. */
function FetchResultDialog({ result, onAnswer }: { result: string; onAnswer: (see: boolean) => void }) {
  return (
    <AlertDialog open dismissible={false}>
      <AlertDialogBackdrop className="question-backdrop" />
      <AlertDialogContent className="question">
        <AlertDialogTitle>Info</AlertDialogTitle>
        <AlertDialogDescription>{`Fetch result: ${result}\n\nSee fetched file?`}</AlertDialogDescription>
        <div className="question-actions">
          <AlertDialogClose render={<Button />} onClick={() => onAnswer(true)}>Yes</AlertDialogClose>
          <AlertDialogClose render={<Button />} onClick={() => onAnswer(false)}>No</AlertDialogClose>
        </div>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** The result of the "Fetch Latest" this page asked for; the startup fetch shows nothing (DV-36). */
function useFetchResult(state: State) {
  const expected = useRef(false);
  const [result, setResult] = useState<string | null>(null);
  const fetch = state.stdlib_fetch;
  useEffect(() => {
    if (!expected.current || !fetch || fetch.running || fetch.result === null) return;
    expected.current = false;
    setResult(fetch.result);
  }, [fetch]);
  return {
    result,
    expect: () => { expected.current = true; },
    clear: () => setResult(null),
  };
}
