import type {
  DeviceModel, KeyEditor, KeyView, ProfileView, RemoveKey, RenameKey, SetAllowAbort, SetDontRepeat, SetKeyColor,
  SetKeyCustomColor,
} from '../generated/core-protocol';
import { cleanKeyLine, cleanKeyName } from '../keyName';

/** The key setting commands the key strip sends (`shell/KeyStrip.tsx`). */
export type KeySettingCommand = RemoveKey | SetKeyColor | SetKeyCustomColor | SetAllowAbort | SetDontRepeat;

/** The colour the "Custom ..." boxes take: the last one picked anywhere (checklist K9, `AppState.last_rgb`). */
export interface LastColor {
  lastColor: string;
}

const DARK_TEXT_LUMA = 145;

function buttonText(line1: string | null, line2: string | null): string {
  if (line1 === null) return '';
  return line2 ? `${cleanKeyLine(line1)}\n${cleanKeyLine(line2)}` : cleanKeyLine(line1);
}

function foreground(color: string): string {
  const part = (offset: number) => parseInt(color.slice(offset, offset + 2), 16);
  return part(1) * 0.299 + part(3) * 0.587 + part(5) * 0.114 > DARK_TEXT_LUMA ? 'black' : 'white';
}

/** A key's file number: slot + 1 on a Pro, the 2020 number on a 2020. */
export function keyNumber(slot: number, model: DeviceModel): number {
  return model === 'dp20' ? Math.floor(slot / 4) * 3 + (slot % 4) + 1 : slot + 1;
}

/** A key's face fields after a change, as `key_grid_flow.key_face` draws them. */
function withFace(key: KeyView, profile: ProfileView): KeyView {
  const background = key.color ?? profile.bg_color;
  const encoder = key.slot >= 20 && key.slot < 26;
  const label = encoder ? key.name ?? '' : buttonText(key.name, key.name_line2);
  return { ...key, background, foreground: foreground(background), label };
}

/** The fake core's key settings: `key_config_flow` over the fake's profiles, enough for the page. */
export class FakeKeySettings {
  constructor(private readonly last: LastColor) {}

  /** `select_key`: a key with its own colour makes that colour the last colour (`_show_key`). */
  select(profile: ProfileView, slot: number): void {
    const color = profile.keys.find((key) => key.slot === slot)?.color;
    if (color) this.last.lastColor = color;
  }

  /** `State.key_editor` for `slot`: a 2020 shows line 1 only (B50). */
  editor(profile: ProfileView, slot: number, model: DeviceModel): KeyEditor {
    const key = profile.keys.find((k) => k.slot === slot);
    if (!key) return { slot, exists: false, name_text: '', script: '', check: null };
    const text = buttonText(key.name, model === 'dp20' ? null : key.name_line2);
    return { slot, exists: true, name_text: text, script: '', check: null };
  }

  /** `rename_key`: line 1 empty changes nothing; a 2020 keeps the key's own line 2; an empty slot gets a key. */
  rename(profile: ProfileView, command: RenameKey, model: DeviceModel): ProfileView {
    const [line1, typed2] = cleanKeyName(command.text);
    if (!line1) return profile;
    const key = profile.keys.find((k) => k.slot === command.slot);
    const line2 = model === 'dp20' ? key?.name_line2 ?? '' : typed2;
    const named: KeyView = key ? { ...key, name: line1, name_line2: line2 } : {
      slot: command.slot, number: keyNumber(command.slot, model), name: line1, name_line2: line2, label: '',
      background: '', foreground: '', color: null, allow_abort: false, dont_repeat: false, has_press_script: false, has_release_script: false, problems: 0,
    };
    const others = profile.keys.filter((k) => k.slot !== command.slot);
    const keys = [...others, withFace(named, profile)].sort((a, b) => a.slot - b.slot);
    return { ...profile, keys };
  }

  /** The undo of `remove_key`: `key` back in its slot, drawn with the profile's current colour. */
  restore(profile: ProfileView, key: KeyView): ProfileView {
    const keys = [...profile.keys.filter((k) => k.slot !== key.slot), withFace(key, profile)].sort((a, b) => a.slot - b.slot);
    return { ...profile, keys };
  }

  /** The other key commands on the key in `slot`; an empty slot changes nothing. */
  edit(profile: ProfileView, slot: number, command: KeySettingCommand): ProfileView {
    const key = profile.keys.find((k) => k.slot === slot);
    if (!key) return profile;
    let next: KeyView | null;
    switch (command.name) {
      case 'remove_key':
        next = null;
        break;
      case 'set_key_color':
        this.last.lastColor = command.color;
        next = { ...key, color: command.color };
        break;
      case 'set_key_custom_color':
        next = { ...key, color: command.enabled ? this.last.lastColor : null };
        break;
      case 'set_allow_abort':
        next = { ...key, allow_abort: command.value };
        break;
      case 'set_dont_repeat':
        next = { ...key, dont_repeat: command.value };
        break;
    }
    const keys = profile.keys.flatMap((k) => (k.slot !== slot ? [k] : next ? [withFace(next, profile)] : []));
    return { ...profile, keys };
  }
}
