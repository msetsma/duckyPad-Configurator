import { Checkbox, CheckboxIndicator } from '@ui-sdk/react/checkbox';
import {
  ColorPicker, ColorPickerArea, ColorPickerAreaThumb, ColorPickerInput, ColorPickerSlider, ColorPickerSliderThumb,
} from '@ui-sdk/react/color-picker';
import { Popover, PopoverClose, PopoverContent, PopoverTitle, PopoverTrigger } from '@ui-sdk/react/popover';
import { useRef, useState } from 'react';
import type {
  DeviceModel, ProfileView, SetDimUnused, SetHalfstep, SetKeydownColor, SetKeydownColorEnabled, SetProfileColor,
} from './generated/core-protocol';
import { Button } from './Button';
import { profileColors } from './profileColors';

export type ProfileSettingCommand = SetProfileColor | SetKeydownColor | SetKeydownColorEnabled | SetDimUnused | SetHalfstep;

interface SettingsProps {
  profile: ProfileView;
  model: DeviceModel;
  disabled: boolean;
  pending?: boolean;
  send: (command: ProfileSettingCommand) => void;
}

export function Toggle({ label, hint, checked, readOnly, disabled, onChange }: {
  label: string; hint?: string; checked: boolean; readOnly: boolean; disabled?: boolean; onChange: (checked: boolean) => void;
}) {
  return (
    <span className="setting-toggle">
      <label>
        <Checkbox checked={checked} readOnly={readOnly} disabled={disabled} onCheckedChange={(next) => onChange(next === true)}>
          <CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator>
        </Checkbox>
        <span>{label}</span>
      </label>
      {hint && <small>{hint}</small>}
    </span>
  );
}

/** Owner round 2, item 28: a palette beside the profile's own colours, bright enough for a key's LEDs. */
export const PALETTE = [
  '#ff0000', '#ff8000', '#ffd000', '#80ff00', '#00ff40', '#00ffc0', '#00c0ff', '#0040ff',
  '#8000ff', '#ff00c0', '#ee82ee', '#ffffff', '#808080', '#0a141e',
] as const;

function Swatches({ label, colors, draft, pick }: {
  label: string; colors: readonly string[]; draft: string; pick: (color: string) => void;
}) {
  return (
    <div className="color-swatches" role="group" aria-label={label}>
      <span className="color-swatches-label" aria-hidden="true">{label}</span>
      <div className="color-swatches-row">
        {colors.map((swatchColor) => (
          <button key={swatchColor} type="button" className="used-color" title={swatchColor.toUpperCase()}
            aria-label={`Use ${swatchColor.toUpperCase()}`} aria-pressed={swatchColor.toLowerCase() === draft.toLowerCase()}
            style={{ backgroundColor: swatchColor }} onClick={() => pick(swatchColor.toLowerCase())} />
        ))}
      </div>
    </div>
  );
}

/**
 * A colour button: its swatch and hex code, named by `label`. It opens a popover beside it titled `title` (owner
 * round 2, items 12, 28 and 29): the profile's colours (`used`) and a palette as swatches, a hue and saturation area,
 * a hex field and a preview of the old colour beside the new one. Apply sends the colour.
 */
export function ColorSetting({ label, title, color, disabled, pending, used = [], onApply }: {
  label: string; title: string; color: string; disabled: boolean; pending: boolean; used?: readonly string[];
  onApply: (color: string) => void;
}) {
  const [draft, setDraft] = useState(color);
  const trigger = useRef<HTMLButtonElement>(null);
  const swatch = <><span className="profile-color-swatch" style={{ backgroundColor: color }} />{color.toUpperCase()}</>;
  if (disabled) return <Button className="color-btn" disabled aria-label={label}>{swatch}</Button>;
  return (
    <Popover onOpenChange={(open) => { if (open) setDraft(color); }}>
      <PopoverTrigger render={<Button className="color-btn" aria-label={label} ref={trigger} />} focusableWhenDisabled disabled={pending}>
        {swatch}
      </PopoverTrigger>
      {/* The button again after Apply or Cancel, also inside the profile settings dialog. */}
      <PopoverContent className="color-popover" side="right" align="start" sideOffset={8} finalFocus={() => trigger.current}>
        <PopoverTitle className="color-popover-title">{title}</PopoverTitle>
        {used.length > 0 && <Swatches label="Colors in this profile" colors={used} draft={draft} pick={setDraft} />}
        <Swatches label="Palette" colors={PALETTE} draft={draft} pick={setDraft} />
        <ColorPicker className="profile-color-picker" aria-label={label} format="hex" value={draft}
          onValueChange={(next) => setDraft(next.slice(0, 7))}>
          <ColorPickerArea><ColorPickerAreaThumb /></ColorPickerArea>
          <ColorPickerSlider channel="hue"><ColorPickerSliderThumb /></ColorPickerSlider>
          <div className="color-popover-row">
            <span className="color-preview" role="img" aria-label={`Was ${color.toUpperCase()}, now ${draft.toUpperCase()}`}>
              <span style={{ backgroundColor: color }} /><span style={{ backgroundColor: draft }} />
            </span>
            <ColorPickerInput aria-label="Hex color" />
          </div>
        </ColorPicker>
        <div className="question-actions">
          <PopoverClose render={<Button tier="quiet" />}>Cancel</PopoverClose>
          <PopoverClose render={<Button tier="primary" />} onClick={() => onApply(draft)}>Apply</PopoverClose>
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** The selected profile's settings: its colours and dimming. The Pro's knob sensitivity is on the knob cards (owner 33). */
export function ProfileSettings({ profile, model, disabled, pending = false, send }: SettingsProps) {
  const keydown = profile.kd_color !== null;
  return (
    <fieldset className="profile-settings" disabled={disabled} aria-label="Profile settings">
      <div className="setting-row">
        <span className="setting-text">Background color<small>Keys without a color of their own</small></span>
        <ColorSetting pending={pending} label="Background color" title={`Background color for ${profile.name} profile`}
          color={profile.bg_color} disabled={disabled} used={profileColors(profile)} onApply={(color) => send({ name: 'set_profile_color', color })} />
      </div>
      <div className="setting-row">
        <Toggle readOnly={pending} label="Custom key-down color"
          hint={keydown ? 'A held key lights in this color' : 'Turn on to pick the color a held key lights in'}
          checked={keydown} onChange={(enabled) => send({ name: 'set_keydown_color_enabled', enabled })} />
        <ColorSetting pending={pending} label="Activation color" title={`Activation color for ${profile.name} profile`}
          color={profile.kd_color ?? profile.bg_color} disabled={disabled || !keydown} used={profileColors(profile)}
          onApply={(color) => send({ name: 'set_keydown_color', color })} />
      </div>
      <div className="setting-row">
        <Toggle readOnly={pending} label="Dim unused keys" checked={profile.dim_unused}
          onChange={(value) => send({ name: 'set_dim_unused', value })} />
      </div>
      {model === 'pro' && (
        <p className="setting-note">Knob sensitivity is on each knob's card under the pad.</p>
      )}
    </fieldset>
  );
}
