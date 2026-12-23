// The fake core's undo and redo of the model edits, as `core_process.history` keeps them (owner round 2, items 20
// and 35): a copy of the profiles and their scripts before each edit that changed them, with the selection. A name
// or script edit of the slot the last step typed into joins it, so a key made on an empty slot goes in one undo.
import type { Command, EditHistory, ProfileView, ScriptTab } from '../generated/core-protocol';
import type { ScriptsCopy } from './fake-script-editor';

export const HISTORY_LABELS: Partial<Record<Command['name'], string>> = {
  new_profile: 'new profile',
  duplicate_profile: 'duplicate profile',
  import_profile: 'import profile',
  rename_profile: 'rename profile',
  remove_profile: 'remove profile',
  move_profile: 'move profile',
  move_profile_to: 'move profile',
  set_profile_color: 'profile color',
  set_keydown_color: 'key-down color',
  set_keydown_color_enabled: 'key-down color',
  set_dim_unused: 'dim unused keys',
  set_halfstep: 'knob sensitivity',
  set_landscape: 'rotate',
  move_key: 'move key',
  rename_key: 'rename key',
  remove_key: 'remove key',
  paste_key: 'paste key',
  duplicate_key: 'duplicate key',
  insert_snippet: 'insert snippet',
  set_key_color: 'key color',
  set_key_custom_color: 'key color',
  set_allow_abort: 'allow abort',
  set_dont_repeat: "don't repeat",
  store_script: 'edit script',
};

export interface Where {
  readonly row: number | null;
  readonly slot: number | null;
  readonly tab: ScriptTab;
}

export interface ModelCopy {
  readonly profiles: readonly ProfileView[];
  readonly scripts: ScriptsCopy;
  readonly where: Where;
}

export interface Step {
  readonly label: string;
  readonly before: ModelCopy;
  readonly after: Where;
  readonly textSlot: string | null;
}

/** The (row, slot) a name or script edit types into, as text; null for any other edit. */
export function textSlot(command: Command): string | null {
  return command.name === 'rename_key' || command.name === 'store_script' ? `${command.profile}:${command.slot}` : null;
}

export class FakeHistory {
  private undoSteps: Step[] = [];
  private redoSteps: Step[] = [];

  clear(): void {
    this.undoSteps = [];
    this.redoSteps = [];
  }

  /** Keeps `step` when the model changed (`changed`); a text edit of the last step's slot joins it. */
  record(step: Step, changed: boolean): void {
    if (!changed) return;
    this.redoSteps = [];
    const last = this.undoSteps.at(-1);
    if (last && step.textSlot !== null && last.textSlot === step.textSlot) {
      this.undoSteps[this.undoSteps.length - 1] = { ...last, after: step.after };
      return;
    }
    this.undoSteps = [...this.undoSteps, step].slice(-100);
  }

  popUndo(): Step | undefined {
    return this.undoSteps.pop();
  }

  popRedo(): Step | undefined {
    return this.redoSteps.pop();
  }

  pushUndo(step: Step): void {
    this.undoSteps.push(step);
  }

  pushRedo(step: Step): void {
    this.redoSteps.push(step);
  }

  view(): EditHistory {
    return { undo: this.undoSteps.at(-1)?.label ?? null, redo: this.redoSteps.at(-1)?.label ?? null };
  }
}
