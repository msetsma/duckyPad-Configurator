// F24 B2: the one-line strip above the script: the key's name, its colour (a knob action: its knob's sensitivity),
// Allow abort and Don't repeat, Actions, the key tools (copy, paste, duplicate, remove) and the key menu. It never wraps: as the group narrows the labels shorten
// and the options move to the key menu, which always has them (container queries in editor.css).
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '@ui-sdk/react/menu';
import { Switch, SwitchThumb } from '@ui-sdk/react/switch';
import { useSyncExternalStore } from 'react';
import { Button } from '../Button';
import type { KeyView, ProfileView } from '../generated/core-protocol';
import { Icon } from '../icons';
import { copyCommand, pasteCommand, pasteHint } from '../keyClipboard';
import { ENCODER_SLOTS, encoderAction, encoderKnob, encoderTitle, isEncoder } from '../keyGrid';
import { KeyNameBox } from '../KeyNameBox';
import { REDO, UNDO, redoLabel, undoLabel } from '../history';
import { ColorSetting } from '../ProfileSettings';
import { profileColors } from '../profileColors';
import { platformKeys } from '../shortcuts';
import type { EditorEnv } from './editorEnv';

function OnOff({ label, title, checked, disabled, onChange }: {
  label: string; title: string; checked: boolean; disabled: boolean; onChange: (value: boolean) => void;
}) {
  return (
    <label className="switch" title={title}>
      <Switch className="track" checked={checked} disabled={disabled} onCheckedChange={(next) => onChange(next === true)}>
        <SwitchThumb className="thumb" />
      </Switch>
      <span>{label}</span>
    </label>
  );
}

interface KeyStripProps {
  env: EditorEnv;
  profileIndex: number;
  profile: ProfileView;
  /** The selected slot's key, null for an empty slot. */
  keyView: KeyView | null;
  slot: number;
}

export function KeyStrip({ env, profileIndex, profile, keyView, slot }: KeyStripProps) {
  const { state, busy, pending, send, text } = env;
  const stale = !useSyncExternalStore(text.pending.subscribe, text.pending.idle);
  const editor = state.key_editor!;
  const disabled = busy || !state.editable;
  const off = disabled || pending || !keyView;
  const knob = isEncoder(slot);
  const upper = slot < ENCODER_SLOTS.first + 3;
  const lines = state.key_name_limit === 'dp20' || knob ? 1 : 2;
  const halfstep = upper ? profile.upper_halfstep : profile.lower_halfstep;
  const setHalfstep = (value: boolean) => void send({
    name: 'set_halfstep', upper: upper ? value : profile.upper_halfstep, lower: upper ? profile.lower_halfstep : value,
  });
  const copy = copyCommand(state);
  const paste = pasteCommand(state);
  const history = state.history;
  const run = (command: Parameters<typeof send>[0] | null) => () => { if (command) void send(command); };

  return (
    // Ctrl+Z outside a text box undoes the last edit (`history.ts`); the name box keeps Ctrl+Z for its text.
    <div className="strip" role="group" aria-label="Key">
      {/* Owner round 2, item 32: a knob action has no name field; nothing on the pad shows its name. */}
      {knob ? (
        <span className="knob-title" title={encoderTitle(slot)}>
          <Icon name={encoderAction(slot).icon} />Knob {encoderKnob(slot)}<span className="knob-verb">{encoderAction(slot).verb}</span>
        </span>
      ) : (
        <KeyNameBox key={`${profileIndex}:${slot}`} profileIndex={profileIndex} slot={slot} text={editor.name_text}
          limit={state.key_name_limit} lines={lines} exists={!!keyView} disabled={disabled} stale={stale} hidden={false}
          onText={text.put} sendNow={() => { if (!busy) void text.run([]); }} />
      )}
      {knob ? (
        <span className="flags color">
          <OnOff label="Sensitive" title={`Increase ${upper ? 'upper' : 'lower'} encoder sensitivity (only for smooth encoders)`}
            checked={halfstep} disabled={disabled || pending} onChange={setHalfstep} />
        </span>
      ) : (
        <span className="color">
          <ColorSetting pending={pending} label="Key color" title={`Key color for ${keyView?.name ?? ''}`}
            color={keyView?.color ?? profile.bg_color} disabled={disabled || !keyView} used={profileColors(profile)}
            onApply={(color) => void send({ name: 'set_key_color', color })} />
        </span>
      )}
      <span className="flags">
        <OnOff label="Allow abort" title="Press any key to abort the script" checked={keyView?.allow_abort ?? false}
          disabled={off} onChange={(value) => void send({ name: 'set_allow_abort', value })} />
        <OnOff label="Don't repeat" title="Disable auto-repeat while the key is held" checked={keyView?.dont_repeat ?? false}
          disabled={off} onChange={(value) => void send({ name: 'set_dont_repeat', value })} />
      </span>
      <span className="grow" />
      {/* Owner round 2, items 36 and 43: the key's actions as buttons, not only in the menu and the palette. */}
      <Button className="add" icon="code" disabled={disabled || pending || !env.keywords} aria-label="Actions"
        title="Add an action to the script: keys, text, delays, mouse, media"
        onClick={env.openBuilder}><span className="lbl">Actions</span></Button>
      <span className="key-tools" role="group" aria-label="Key tools">
        <Button tier="quiet" icon="copy" className="icon-only" disabled={disabled || pending || !copy} aria-label="Copy key"
          title={`Copy key (${platformKeys('Ctrl+C')})`} onClick={run(copy)} />
        <Button tier="quiet" icon="paste" className="icon-only" disabled={disabled || pending || !paste} aria-label="Paste key"
          title={paste ? `${pasteHint(state)} (${platformKeys('Ctrl+V')})` : pasteHint(state)} onClick={run(paste)} />
        <Button tier="quiet" icon="duplicate" className="icon-only" disabled={off} aria-label="Duplicate key"
          title="Duplicate key into the next empty slot" onClick={run({ name: 'duplicate_key', slot })} />
        <Button tier="quiet" icon="trash" className="icon-only danger-hover" disabled={off} aria-label="Remove key"
          title="Remove key (Undo brings it back)" onClick={run({ name: 'remove_key' })} />
      </span>
      <Menu>
        <MenuTrigger render={<Button tier="quiet" className="icon-only" aria-label="Key menu" title="Key menu" />}>
          <Icon name="more" />
        </MenuTrigger>
        <MenuContent className="profile-menu key-menu" finalFocus="trigger">
          <MenuItem disabled={disabled || pending || !copy} onSelect={run(copy)}>
            Copy key<kbd aria-hidden="true">{platformKeys('Ctrl+C')}</kbd></MenuItem>
          <MenuItem disabled={disabled || pending || !paste} onSelect={run(paste)} title={pasteHint(state)}>
            Paste key<kbd aria-hidden="true">{platformKeys('Ctrl+V')}</kbd></MenuItem>
          <MenuItem disabled={disabled || pending || !history.undo} onSelect={run(UNDO)}>
            {undoLabel(history)}<kbd aria-hidden="true">{platformKeys('Ctrl+Z')}</kbd></MenuItem>
          <MenuItem disabled={disabled || pending || !history.redo} onSelect={run(REDO)}>
            {redoLabel(history)}<kbd aria-hidden="true">{platformKeys('Ctrl+Shift+Z')}</kbd></MenuItem>
          <MenuSeparator className="menu-separator" />
          {!knob && <MenuItem disabled={off} onSelect={run({ name: 'set_key_custom_color', enabled: keyView?.color == null })}>
            {keyView?.color == null ? 'Use a color of its own' : "Use the profile's color"}</MenuItem>}
          <MenuItem disabled={off} onSelect={run({ name: 'set_allow_abort', value: !keyView?.allow_abort })}>
            {keyView?.allow_abort ? 'Allow abort: on' : 'Allow abort: off'}</MenuItem>
          <MenuItem disabled={off} onSelect={run({ name: 'set_dont_repeat', value: !keyView?.dont_repeat })}>
            {keyView?.dont_repeat ? "Don't repeat: on" : "Don't repeat: off"}</MenuItem>
          {knob && <MenuItem disabled={disabled || pending} onSelect={() => setHalfstep(!halfstep)}>
            {halfstep ? 'Sensitive: on' : 'Sensitive: off'}</MenuItem>}
          <MenuSeparator className="menu-separator" />
          <MenuItem disabled={disabled} onSelect={env.openSnippets}>Snippet library...</MenuItem>
          <MenuItem disabled={off} onSelect={run({ name: 'duplicate_key', slot })}>Duplicate key</MenuItem>
          <MenuItem disabled={off} onSelect={run({ name: 'remove_key' })}>Remove key</MenuItem>
        </MenuContent>
      </Menu>
    </div>
  );
}
