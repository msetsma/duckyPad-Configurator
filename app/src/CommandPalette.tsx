// F20: the command palette. Ctrl+K (Cmd+K on macOS) finds every page command, profile and key by name. A command runs
// the handler of its control (`commands.ts`); a profile is shown as its tab shows it; a key is shown in its profile
// and selected, as a click on the pad selects it.
import {
  Command as CommandRoot,
  CommandEmpty,
  CommandGroup,
  CommandGroupLabel,
  CommandInput,
  CommandItem,
  CommandList,
  type SearchFilter,
} from '@ui-sdk/react/command';
import { Dialog, DialogBackdrop, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { useEffect, useRef, useState } from 'react';
import type { PageCommand } from './commands';
import type { Command, Reply, State } from './generated/core-protocol';
import { channelPage, isChannel, slotName } from './keyGrid';
import type { KeyIndex } from './keyIndex';
import { dialogOpen } from './pageDialog';
import { isPaletteKey, platformKeys } from './shortcuts';

interface Entry {
  readonly id: string;
  readonly label: string;
  /** Where it is: the profile of a key, the number of a profile. */
  readonly detail?: string;
  readonly keys?: string;
  readonly keywords?: string[];
  readonly disabled: boolean;
  readonly run: () => void;
}

interface CommandPaletteProps {
  state: State;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  locked: boolean;
  commands: readonly PageCommand[];
  keys: KeyIndex;
  send: (command: Command | readonly Command[]) => Promise<Reply | null>;
  /** F24: a profile (false) or a key (true) was picked: the Edit room shows it, a key with the cursor in its script. */
  onPick?: (key: boolean) => void;
  onClose: () => void;
}

/** Every word typed is in the entry's text; a label that starts with the text ranks first. */
const filter: SearchFilter<string> = (item, query) => {
  const text = [item.label, ...(item.keywords ?? [])].join(' ').toLowerCase();
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.every((word) => text.includes(word))) return 0;
  return item.label.toLowerCase().startsWith(query.trim().toLowerCase()) ? 2 : 1;
};

export function CommandPalette({ state, locked, commands, keys, send, onPick, onClose }: CommandPaletteProps) {
  const picked = (key: boolean) => (entry: Entry): Entry => ({ ...entry, run: () => { onPick?.(key); entry.run(); } });
  const groups: readonly [string, readonly Entry[]][] = [
    ['Commands', commands.filter((command) => command.section !== 'insert')],
    ['Insert', commands.filter((command) => command.section === 'insert')],
    ['Profiles', profileEntries(state, locked, send).map(picked(false))],
    ['Keys', keyEntries(state, locked, keys, send).map(picked(true))],
  ];
  const choose = (entry: Entry) => {
    onClose();
    entry.run();
  };
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question palette">
        <DialogTitle className="palette-title">Command palette</DialogTitle>
        <CommandRoot filter={filter} loop={false}>
          <CommandInput className="palette-input" aria-label="Find a command, profile or key"
            placeholder="Type a command, profile or key name"
            onKeyDown={(event) => {
              // Esc closes at once, also with text typed (the list's own Esc would only clear it).
              if (event.key !== 'Escape') return;
              event.preventDefault();
              onClose();
            }} />
          <CommandEmpty className="palette-empty">Nothing matches.</CommandEmpty>
          <CommandList className="palette-list">
            {groups.filter(([, entries]) => entries.length > 0).map(([name, entries]) => (
              <CommandGroup key={name} className="palette-group">
                <CommandGroupLabel className="palette-group-label">{name}</CommandGroupLabel>
                {entries.map((entry) => (
                  <CommandItem key={entry.id} value={entry.id} label={entry.label} keywords={entry.keywords}
                    disabled={entry.disabled} className="palette-item" onSelect={() => choose(entry)}>
                    <span className="palette-label">{entry.label}</span>
                    {entry.detail && <span className="palette-detail">{entry.detail}</span>}
                    {entry.keys && <kbd>{platformKeys(entry.keys)}</kbd>}
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
        </CommandRoot>
      </DialogContent>
    </Dialog>
  );
}

/** A profile, shown as a pick of its tab shows it (`select_profile`). */
function profileEntries(state: State, locked: boolean, send: CommandPaletteProps['send']): Entry[] {
  return state.profile_names.map((name, index) => ({
    id: `profile:${index}`,
    label: name,
    detail: index === state.selected_profile ? 'Shown' : `Profile ${index + 1}`,
    disabled: locked || !state.editable,
    run: () => { if (index !== state.selected_profile) void send({ name: 'select_profile', index }); },
  }));
}

/** The keys of the profiles the page has shown, the shown profile's first. */
function keyEntries(state: State, locked: boolean, keys: KeyIndex, send: CommandPaletteProps['send']): Entry[] {
  const shown = state.profile?.name;
  const names = [...keys.keys()].sort((a, b) => Number(b === shown) - Number(a === shown));
  return names.flatMap((profile) => (keys.get(profile) ?? []).map((key) => {
    const where = slotName(key.slot, state.device_model, key);
    return {
      id: `key:${profile}:${key.slot}`,
      label: [key.name, key.name_line2].filter(Boolean).join(' ') || where,
      detail: `${profile} · ${where}`,
      keywords: [profile, where],
      disabled: locked || !state.editable,
      run: () => void send(showKey(state, profile, key.slot)),
    };
  }));
}

/** The commands that show `slot` of `profile` and select it: its profile, its module page, then the key. */
export function showKey(state: State, profile: string, slot: number): Command[] {
  const index = state.profile_names.indexOf(profile);
  const commands: Command[] = index === state.selected_profile ? [] : [{ name: 'select_profile', index }];
  // A profile pick shows module 1 (`select_profile`).
  const page = commands.length ? 0 : state.expansion_page;
  const turns = isChannel(slot) ? channelPage(slot) - page : 0;
  for (let turn = 0; turn < Math.abs(turns); turn++) commands.push({ name: 'turn_page', direction: turns > 0 ? 'next' : 'previous' });
  commands.push({ name: 'select_key', slot });
  return commands;
}

/**
 * Whether the palette is open. Ctrl+K opens it while `enabled` and no dialog of the page is open; it closes when the
 * page turns `enabled` off (an operation, a core question). A Ctrl+K while a command waits for its reply (`ready`
 * off) opens it when the reply comes: an editor tab switch sends a command, so a Ctrl+K right after one was lost.
 */
export function usePalette(enabled: boolean, ready: boolean): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(false);
  const [wanted, setWanted] = useState(false);
  if (open && !enabled) setOpen(false);
  if (wanted && !enabled) setWanted(false);
  if (wanted && enabled && ready) {
    setWanted(false);
    if (!dialogOpen()) setOpen(true);
  }
  const latest = useRef({ enabled, ready });
  latest.current = { enabled, ready };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || !isPaletteKey(event)) return;
      event.preventDefault(); // never the webview's own Ctrl+K
      if (event.repeat || !latest.current.enabled || dialogOpen()) return;
      if (latest.current.ready) setOpen(true);
      else setWanted(true);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
  return [open, setOpen];
}
