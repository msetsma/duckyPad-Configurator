// The fake core's key grid commands (slice 4.4), as `key_grid_flow` runs them in the core.
import type { DeviceModel, KeyEditor, KeyNameLimitKind, MoveKey, ProfileView, SelectKey, SetLandscape } from '../generated/core-protocol';

export type FakeGridCommand = SelectKey | MoveKey | SetLandscape;

/** The parts of the state a grid command changes. */
export interface GridChange {
  profile: ProfileView;
  selected_key: number | null;
  key_editor: KeyEditor | null;
  key_name_limit: KeyNameLimitKind | null;
}

/** The key's file number on the target: slot + 1 on a Pro, the 2020 number on a 2020, null where a 2020 has none. */
function targetNumber(slot: number, model: DeviceModel): number | null {
  if (model !== 'dp20') return slot + 1;
  return slot < 20 && slot % 4 !== 3 ? Math.floor(slot / 4) * 3 + slot % 4 + 1 : null;
}

export function nameLimit(model: DeviceModel, landscape: boolean): KeyNameLimitKind {
  if (model === 'dp20') return 'dp20';
  return landscape ? 'landscape' : 'portrait';
}

/** The editor of `slot` as `click_key` shows it: the name box and the On Press script (the fake keeps none). */
function editorOf(profile: ProfileView, slot: number): KeyEditor {
  const key = profile.keys.find((item) => item.slot === slot);
  const name = [key?.name, key?.name_line2].filter((line) => line).join('\n');
  return { slot, exists: !!key, name_text: name, script: '', check: null };
}

/**
 * Run `command` on `profile`; null when the core refuses it (`invalid`): a slot the grid does not show.
 * `selected` is the selected key before the command.
 */
export function runGridCommand(
  command: FakeGridCommand, profile: ProfileView, visible: readonly number[], model: DeviceModel, selected: number | null,
): GridChange | null {
  const shown = (slot: number) => visible.includes(slot);
  const select = (next: ProfileView, slot: number | null): GridChange => ({
    profile: next, selected_key: slot, key_editor: slot === null ? null : editorOf(next, slot),
    key_name_limit: nameLimit(model, next.landscape),
  });
  switch (command.name) {
    case 'select_key':
      return shown(command.slot) ? select(profile, command.slot) : null;
    case 'set_landscape':
      return select({ ...profile, landscape: command.value }, selected);
    case 'move_key': {
      const { source, destination } = command;
      if (!shown(source) || !shown(destination)) return null;
      // `start_drag` forgets a drag from an empty slot, or onto its own slot.
      if (source === destination || !profile.keys.some((key) => key.slot === source)) return select(profile, selected);
      const swapped = (slot: number) => (slot === source ? destination : slot === destination ? source : slot);
      const keys = profile.keys
        .map((key) => ({ ...key, slot: swapped(key.slot), number: targetNumber(swapped(key.slot), model) }))
        .sort((a, b) => a.slot - b.slot);
      return select({ ...profile, keys }, destination);
    }
  }
}
