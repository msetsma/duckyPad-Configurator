// The fake core's key clipboard (F22c), as `core_process.key_clipboard` runs `copy_key` and `paste_key`: the copied key
// lives in the core for its whole life (it outlasts a load), a paste replaces the slot's key and selects the slot, and
// `undo` (`fake-history.ts`) puts the replaced key back. Nothing goes on the OS clipboard.
import type { CopyKey, ErrorCode, KeyClipView, KeyView, PasteKey, ProfileView, ScriptTab, State } from '../generated/core-protocol';
import { keyNumber, type FakeKeySettings } from './fake-key-settings';
import type { FakeScripts } from './fake-script-editor';

export type ClipCommand = CopyKey | PasteKey;

/** A key without its place, as `KeyClip`: its name lines, colour, options and both scripts. */
export interface Clip {
  readonly key: Pick<KeyView, 'name' | 'name_line2' | 'color' | 'allow_abort' | 'dont_repeat'>;
  readonly scripts: Record<ScriptTab, string>;
}

export interface ClipHost {
  state(): State;
  profiles(): ProfileView[];
  setProfile(index: number, profile: ProfileView): void;
  publish(change: Partial<Omit<State, 'type' | 'version' | 'profile_summaries'>>): void;
  unsaved(): boolean;
  readonly scripts: FakeScripts;
  readonly keySettings: FakeKeySettings;
}

const EMPTY_CLIPBOARD = 'nothing to paste: copy a key first';

function clipOf(key: KeyView, scripts: Record<ScriptTab, string>): Clip {
  const { name, name_line2, color, allow_abort, dont_repeat } = key;
  return { key: { name, name_line2, color, allow_abort, dont_repeat }, scripts };
}

export class FakeKeyClipboard {
  private clip: Clip | null = null;

  constructor(private readonly host: ClipHost) {}

  /** A command's result: null for ok, or an error code with its message (`invalid`, as the core's editor says it). */
  handle(command: ClipCommand, source = this.clip): [ErrorCode, string] | null {
    const state = this.host.state();
    const index = state.selected_profile;
    if (!state.editable) return ['invalid', 'Nothing to edit yet: open a profile folder or connect a duckyPad first.'];
    if (index === null) return ['invalid', 'Select a profile first.'];
    if (!state.visible_slots.includes(command.slot)) return ['invalid', `slot ${command.slot} is not shown`];
    const profile = this.host.profiles()[index];
    if (command.name === 'copy_key') return this.copy(command.slot);
    if (!source) return ['invalid', EMPTY_CLIPBOARD];
    this.paste(index, profile, command.slot, source);
    return null;
  }

  /** `duplicate_key`: the key in `slot` again in the next empty shown slot after it, knobs skipped. */
  duplicate(slot: number): [ErrorCode, string] | null {
    const clip = this.snapshot(slot);
    if (!clip) return ['invalid', `slot ${slot} holds no key to duplicate`];
    const state = this.host.state();
    const profile = this.host.profiles()[state.selected_profile!];
    const free = [...state.visible_slots].sort((a, b) => a - b)
      .filter((s) => !profile.keys.some((key) => key.slot === s) && (s < 20 || s > 25));
    const target = free.find((s) => s > slot) ?? free[0];
    if (target === undefined) return ['invalid', 'no empty key slot to duplicate into'];
    return this.handle({ name: 'paste_key', slot: target }, clip);
  }

  snapshot(slot: number | null): Clip | null {
    if (slot === null) return this.clip;
    const state = this.host.state();
    if (!state.editable || state.selected_profile === null || !state.visible_slots.includes(slot)) return null;
    const profile = this.host.profiles()[state.selected_profile];
    const key = profile.keys.find((k) => k.slot === slot);
    return key ? clipOf(key, this.host.scripts.texts(profile.name, key)) : null;
  }

  private copy(slot: number): [ErrorCode, string] | null {
    const clip = this.snapshot(slot);
    if (!clip) return ['invalid', `slot ${slot} holds no key to copy`];
    this.clip = clip;
    this.host.publish({ clipboard: this.view() });
    return null;
  }

  private paste(index: number, before: ProfileView, slot: number, clip: Clip): void {
    const { scripts, keySettings, state } = this.host;
    scripts.take(before.name, slot);
    // In the loaded keys' field order: the fake compares profiles as JSON for Unsaved.
    const { name, name_line2, color, allow_abort, dont_repeat } = clip.key;
    const pasted: KeyView = {
      slot, number: keyNumber(slot, state().device_model), name, name_line2, label: '', foreground: '', background: '',
      color, allow_abort, dont_repeat, has_press_script: clip.scripts.press.trim() !== '',
      has_release_script: clip.scripts.release.trim() !== '', problems: 0,
    };
    const profile = keySettings.restore(before, pasted);
    scripts.put(before.name, slot, clip.scripts);
    this.host.setProfile(index, profile);
    keySettings.select(profile, slot);
    this.host.publish({ profile, selected_key: slot, tab: 'press', unsaved: this.host.unsaved() });
    scripts.refresh('unforced');
  }

  /** `State.clipboard`: what Paste would put in a slot. */
  private view(): KeyClipView | null {
    if (!this.clip) return null;
    const { name, name_line2, color } = this.clip.key;
    return { name, name_line2, color };
  }
}
