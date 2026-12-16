// Slice 4.7 and F18 R10, the app menu: Import, Export, the backups and log folders, the stdlib fetch, the links,
// the app update notice, the shortcut sheet and Settings. Its items are the page commands of its sections
// (`commands.ts`, F20); a new entry joins its section there.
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
import { Fragment, useEffect, useRef, useState } from 'react';
import { AppUpdateDialog } from './AppUpdateDialog';
import { MENU_SECTIONS, type MenuDialog, type PageCommand } from './commands';
import type { Command, Reply, State } from './generated/core-protocol';
import { Button } from './Button';
import { NewPadCopyDialog, PadListDialog, RenamePadCopyDialog } from './PadCopies';
import { EXPORT_LOCATION } from './profileTransfer';
import { SettingsDialog, type SettingsProps } from './SettingsDialog';
import { ShortcutSheet, useSheetKey } from './ShortcutSheet';

/** The menu's open dialog and the stdlib fetch it waits for. The frame holds them, so the palette opens them too. */
export function useMenuDialogs(state: State | null) {
  const [dialog, setDialog] = useState<MenuDialog>(null);
  return { dialog, setDialog, fetchResult: useFetchResult(state) };
}

type MenuDialogs = ReturnType<typeof useMenuDialogs>;

interface MoreMenuProps {
  state: State;
  disabled: boolean;
  /** Blocks the fetch result while a core question or an operation holds the page. */
  blocked: boolean;
  /** The page's commands; the menu shows those of its sections. */
  commands: readonly PageCommand[];
  menu: MenuDialogs;
  send: (command: Command) => Promise<Reply | null>;
  chooseFolder: (title: string) => Promise<string | null>;
  settings: SettingsProps;
  /** Download release `tag`, then close the app to install it (the shell's updater). */
  installUpdate: (tag: string) => Promise<void>;
}

export function MoreMenu({ state, disabled, blocked, commands, menu, send, chooseFolder, settings, installUpdate }: MoreMenuProps) {
  const { dialog, setDialog, fetchResult } = menu;
  const close = () => setDialog(null);
  useSheetKey(!disabled, () => setDialog('shortcuts'));
  const update = state.app_update;
  const sections = MENU_SECTIONS.map((section) => commands.filter((command) => command.section === section))
    .filter((items) => items.length > 0);

  return (
    <>
      <Menu>
        <MenuTrigger render={<Button />} className="more-trigger" focusableWhenDisabled={disabled} disabled={disabled}
          aria-label={update?.update_available ? 'More (app update available)' : 'More'}>
          More{update?.update_available && <span className="update-dot" aria-hidden="true" />}
        </MenuTrigger>
        <MenuContent className="profile-menu more-menu">
          {sections.map((items, index) => (
            <Fragment key={items[0].section}>
              {index > 0 && <MenuSeparator className="menu-separator" />}
              {items.map((item) => (
                <MenuItem key={item.id} disabled={item.disabled} onSelect={item.run}
                  className={item.id === 'app_update' ? `app-update${update?.update_available ? ' available' : ''}` : undefined}>
                  {item.label}
                </MenuItem>
              ))}
            </Fragment>
          ))}
        </MenuContent>
      </Menu>
      {dialog === 'export' && (
        <ExportDialog names={state.profile_names} chooseFolder={chooseFolder} onClose={close}
          onExport={(profiles, folder) => void send({ name: 'export_profiles', profiles, folder })} />
      )}
      {dialog === 'shortcuts' && <ShortcutSheet onClose={close} />}
      {dialog === 'settings' && <SettingsDialog {...settings} onClose={close} />}
      <PadDialogs state={state} dialog={dialog} setDialog={setDialog} locked={disabled} send={send} />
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

/** The pad copy dialog that is open (F8 §6), if any. The empty screen opens them too. */
export function PadDialogs({ state, dialog, setDialog, locked, send }: {
  state: State;
  dialog: MenuDialog;
  setDialog: (dialog: MenuDialog) => void;
  locked: boolean;
  send: (command: Command) => Promise<Reply | null>;
}) {
  const close = () => setDialog(null);
  if (dialog === 'pad_list')
    return <PadListDialog state={state} locked={locked} send={send} onNew={() => setDialog('new_pad_copy')} onClose={close} />;
  if (dialog === 'new_pad_copy') return <NewPadCopyDialog locked={locked} send={send} onClose={close} />;
  if (dialog === 'rename_pad_copy') return <RenamePadCopyDialog state={state} locked={locked} send={send} onClose={close} />;
  return null;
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
function useFetchResult(state: State | null) {
  const expected = useRef(false);
  const [result, setResult] = useState<string | null>(null);
  const fetch = state?.stdlib_fetch;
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
