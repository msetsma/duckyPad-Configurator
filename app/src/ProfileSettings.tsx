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

export type ProfileSettingCommand = SetProfileColor | SetKeydownColor | SetKeydownColorEnabled | SetDimUnused | SetHalfstep;

interface SettingsProps {
  profile: ProfileView;
  model: DeviceModel;
  disabled: boolean;
  pending?: boolean;
  send: (command: ProfileSettingCommand) => void;
}

export function Toggle({ label, checked, readOnly, disabled, onChange }: {
  label: string; checked: boolean; readOnly: boolean; disabled?: boolean; onChange: (checked: boolean) => void;
}) {
  return (
    <label className="setting-toggle">
      <Checkbox checked={checked} readOnly={readOnly} disabled={disabled} onCheckedChange={(next) => onChange(next === true)}>
        <CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator>
      </Checkbox>
      {label}
    </label>
  );
}

export function ColorSetting({ label, title, color, disabled, pending, onApply }: {
  label: string; title: string; color: string; disabled: boolean; pending: boolean; onApply: (color: string) => void;
}) {
  const [draft, setDraft] = useState(color);
  const swatch = <><span className="profile-color-swatch" style={{ backgroundColor: color }} />{label}</>;
  if (disabled) return <Button disabled>{swatch}</Button>;
  return (
    <Dialog onOpenChange={(open) => { if (open) setDraft(color); }}>
      <DialogTrigger render={<Button />} focusableWhenDisabled disabled={pending}>{swatch}</DialogTrigger>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle>{title}</DialogTitle>
        <ColorPicker className="profile-color-picker" aria-label={label} format="hex" value={draft}
          onValueChange={(next) => setDraft(next.slice(0, 7))}>
          <ColorPickerArea><ColorPickerAreaThumb /></ColorPickerArea>
          <ColorPickerSlider channel="hue"><ColorPickerSliderThumb /></ColorPickerSlider>
          <ColorPickerInput aria-label="Hex color" />
        </ColorPicker>
        <div className="question-actions">
          <DialogClose render={<Button />}>Cancel</DialogClose>
          <DialogClose render={<Button tier="primary" />} onClick={() => onApply(draft)}>Apply</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function ProfileSettings({ profile, model, disabled, pending = false, send }: SettingsProps) {
  return (
    <fieldset className="profile-settings" disabled={disabled}>
      <legend>Profile settings</legend>
      <ColorSetting pending={pending} label="Background color" title={`Background color for ${profile.name} profile`}
        color={profile.bg_color} disabled={disabled} onApply={(color) => send({ name: 'set_profile_color', color })} />
      <Toggle readOnly={pending} label="Custom key-down color" checked={profile.kd_color !== null}
        onChange={(enabled) => send({ name: 'set_keydown_color_enabled', enabled })} />
      <ColorSetting pending={pending} label="Activation color" title={`Activation color for ${profile.name} profile`}
        color={profile.kd_color ?? profile.bg_color} disabled={disabled || profile.kd_color === null}
        onApply={(color) => send({ name: 'set_keydown_color', color })} />
      <Toggle readOnly={pending} label="Dim unused keys" checked={profile.dim_unused}
        onChange={(value) => send({ name: 'set_dim_unused', value })} />
      {model === 'pro' && <>
        <Toggle readOnly={pending} label="Increase upper encoder sensitivity" checked={profile.upper_halfstep}
          onChange={(upper) => send({ name: 'set_halfstep', upper, lower: profile.lower_halfstep })} />
        <Toggle readOnly={pending} label="Increase lower encoder sensitivity" checked={profile.lower_halfstep}
          onChange={(lower) => send({ name: 'set_halfstep', upper: profile.upper_halfstep, lower })} />
      </>}
    </fieldset>
  );
}
