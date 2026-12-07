import { Checkbox, CheckboxIndicator } from '@ui-sdk/react/checkbox';
import {
  ColorPicker, ColorPickerArea, ColorPickerAreaThumb, ColorPickerInput, ColorPickerSlider, ColorPickerSliderThumb,
} from '@ui-sdk/react/color-picker';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle, DialogTrigger } from '@ui-sdk/react/dialog';
import { useState } from 'react';
import type {
  DeviceModel, ProfileView, SetDimUnused, SetHalfstep, SetKeydownColor, SetKeydownColorEnabled, SetProfileColor,
} from './generated/core-protocol';

export type ProfileSettingCommand = SetProfileColor | SetKeydownColor | SetKeydownColorEnabled | SetDimUnused | SetHalfstep;

interface SettingsProps {
  profile: ProfileView;
  model: DeviceModel;
  disabled: boolean;
  send: (command: ProfileSettingCommand) => void;
}

function Toggle({ label, checked, onChange }: {
  label: string; checked: boolean; onChange: (checked: boolean) => void;
}) {
  return (
    <label className="setting-toggle">
      <Checkbox checked={checked} onCheckedChange={(next) => onChange(next === true)}>
        <CheckboxIndicator aria-hidden="true">✓</CheckboxIndicator>
      </Checkbox>
      {label}
    </label>
  );
}

function ColorSetting({ label, title, color, disabled, onApply }: {
  label: string; title: string; color: string; disabled: boolean; onApply: (color: string) => void;
}) {
  const [draft, setDraft] = useState(color);
  const swatch = <><span className="profile-color-swatch" style={{ backgroundColor: color }} />{label}</>;
  if (disabled) return <button type="button" className="btn" disabled>{swatch}</button>;
  return (
    <Dialog onOpenChange={(open) => { if (open) setDraft(color); }}>
      <DialogTrigger className="btn">{swatch}</DialogTrigger>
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
          <DialogClose className="btn">Cancel</DialogClose>
          <DialogClose className="btn primary" onClick={() => onApply(draft)}>Apply</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function ProfileSettings({ profile, model, disabled, send }: SettingsProps) {
  return (
    <fieldset className="profile-settings" disabled={disabled}>
      <legend>Profile settings</legend>
      <ColorSetting label="Background color" title={`Background color for ${profile.name} profile`}
        color={profile.bg_color} disabled={disabled} onApply={(color) => send({ name: 'set_profile_color', color })} />
      <Toggle label="Custom key-down color" checked={profile.kd_color !== null}
        onChange={(enabled) => send({ name: 'set_keydown_color_enabled', enabled })} />
      <ColorSetting label="Activation color" title={`Activation color for ${profile.name} profile`}
        color={profile.kd_color ?? profile.bg_color} disabled={disabled || profile.kd_color === null}
        onApply={(color) => send({ name: 'set_keydown_color', color })} />
      <Toggle label="Dim unused keys" checked={profile.dim_unused}
        onChange={(value) => send({ name: 'set_dim_unused', value })} />
      {model === 'pro' && <>
        <Toggle label="Increase upper encoder sensitivity" checked={profile.upper_halfstep}
          onChange={(upper) => send({ name: 'set_halfstep', upper, lower: profile.lower_halfstep })} />
        <Toggle label="Increase lower encoder sensitivity" checked={profile.lower_halfstep}
          onChange={(lower) => send({ name: 'set_halfstep', upper: profile.upper_halfstep, lower })} />
      </>}
    </fieldset>
  );
}
