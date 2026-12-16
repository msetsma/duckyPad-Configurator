import { Checkbox, CheckboxIndicator } from '@ui-sdk/react/checkbox';
import {
  ColorPicker, ColorPickerArea, ColorPickerAreaThumb, ColorPickerInput, ColorPickerSlider, ColorPickerSliderThumb,
} from '@ui-sdk/react/color-picker';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle, DialogTrigger } from '@ui-sdk/react/dialog';
import { useState } from 'react';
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

/**
 * A colour button: its swatch and hex code, named by `label`; it opens a picker titled `title`, with a swatch for each
 * colour in `used` (the profile's, owner issue 12) that picks it.
 */
export function ColorSetting({ label, title, color, disabled, pending, used = [], onApply }: {
  label: string; title: string; color: string; disabled: boolean; pending: boolean; used?: readonly string[];
  onApply: (color: string) => void;
}) {
  const [draft, setDraft] = useState(color);
  const swatch = <><span className="profile-color-swatch" style={{ backgroundColor: color }} />{color.toUpperCase()}</>;
  if (disabled) return <Button className="color-btn" disabled aria-label={label}>{swatch}</Button>;
  return (
    <Dialog onOpenChange={(open) => { if (open) setDraft(color); }}>
      <DialogTrigger render={<Button className="color-btn" aria-label={label} />} focusableWhenDisabled disabled={pending}>
        {swatch}
      </DialogTrigger>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle>{title}</DialogTitle>
        <ColorPicker className="profile-color-picker" aria-label={label} format="hex" value={draft}
          onValueChange={(next) => setDraft(next.slice(0, 7))}>
          <ColorPickerArea><ColorPickerAreaThumb /></ColorPickerArea>
          <ColorPickerSlider channel="hue"><ColorPickerSliderThumb /></ColorPickerSlider>
          <ColorPickerInput aria-label="Hex color" />
        </ColorPicker>
        {used.length > 0 && (
          <div className="used-colors" role="group" aria-label="Colors in this profile">
            {used.map((swatchColor) => (
              <button key={swatchColor} type="button" className="used-color" title={swatchColor} aria-label={`Use ${swatchColor}`}
                aria-pressed={swatchColor === draft.toUpperCase()} style={{ backgroundColor: swatchColor }}
                onClick={() => setDraft(swatchColor.toLowerCase())} />
            ))}
          </div>
        )}
        <div className="question-actions">
          <DialogClose render={<Button />}>Cancel</DialogClose>
          <DialogClose render={<Button tier="primary" />} onClick={() => onApply(draft)}>Apply</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** The selected profile's settings, shown when no key is selected: its colours, dimming and the Pro's knob sensitivity. */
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
      {model === 'pro' && <>
        <div className="setting-label"><span>Knob sensitivity</span><small>Only for smooth encoders</small></div>
        <div className="setting-row">
          <Toggle readOnly={pending} label="Increase upper encoder sensitivity" checked={profile.upper_halfstep}
            onChange={(upper) => send({ name: 'set_halfstep', upper, lower: profile.lower_halfstep })} />
        </div>
        <div className="setting-row">
          <Toggle readOnly={pending} label="Increase lower encoder sensitivity" checked={profile.lower_halfstep}
            onChange={(lower) => send({ name: 'set_halfstep', upper: profile.upper_halfstep, lower })} />
        </div>
      </>}
    </fieldset>
  );
}
