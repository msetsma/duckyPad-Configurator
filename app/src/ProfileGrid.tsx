import { Button as UiButton } from '@ui-sdk/react/button';
import { Switch, SwitchThumb } from '@ui-sdk/react/switch';
import { useRef, useState, type CSSProperties, type KeyboardEvent } from 'react';
import { Button } from './Button';
import type { KeyView, MoveKey, ProfileView, SelectKey, SetHalfstep, SetLandscape, State, TurnPage } from './generated/core-protocol';
import {
  arrowTarget, channelCaption, encoderAction, encoderCaption, encoderKnob, encoderTitle, encoderName, isChannel, isEncoder, portraitCell,
  switchCaption,
  switchColumns, switchOrder,
} from './keyGrid';
import { landscapeNameWarning, longNameKeys } from './keyName';
import type { ModuleStrip } from './moduleStrip';
import { PadSide } from './PadSide';
import { useKeyDrag } from './useKeyDrag';
import { Icon } from './icons';

export type KeyGridCommand = SelectKey | MoveKey | TurnPage | SetLandscape | SetHalfstep;

interface GridProps {
  state: State;
  profile: ProfileView;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  disabled: boolean;
  send: (command: KeyGridCommand) => void;
  /** F24: the keys as plain tiles, without the case. */
  /** F24: a reading of the slot's press script, when the page has seen it. */
  hint?: (slot: number) => string | undefined;
  /** F24 J1: a click (not a key press) picked the slot, so the script takes the cursor. */
  onPointerPick?: (slot: number) => void;
  /** Any pick of a slot (click, Enter or Space), so the editor shows its tab even when it was selected already. */
  onPick?: (slot: number) => void;
  /** Owner issue 5: whether the expansion module strip shows (default yes), and the choice; without it no Hide button. */
  modules?: ModuleStrip;
}

/** A block of slots that arrow keys move through: the switches, the encoders, the shown module's channels. */
interface Block {
  label: string;
  className: string;
  slots: number[];
  columns: number;
}

export function ProfileGrid({ state, profile, disabled, send, hint, onPointerPick, onPick, modules }: GridProps) {
  const model = state.device_model;
  const visible = state.visible_slots;
  const keys = new Map(profile.keys.map((key) => [key.slot, key]));
  const editable = state.editable && !disabled;
  const grid = useRef<HTMLDivElement>(null);
  const buttons = useRef(new Map<number, HTMLButtonElement>());
  const [focusSlot, setFocusSlot] = useState<number | null>(null);
  const [carrySource, setCarry] = useState<number | null>(null);
  // A carry belongs to one profile: a removed or renamed profile ends it.
  const scope = `${state.selected_profile}
${profile.name}`;
  const [shownScope, setShownScope] = useState(scope);
  if (shownScope !== scope) {
    setShownScope(scope);
    setCarry(null);
  }
  // A carry whose slot the grid no longer shows (another module page) ends for good (B82).
  const carry = carrySource !== null && visible.includes(carrySource) && keys.has(carrySource) ? carrySource : null;
  if (carrySource !== null && carry === null) setCarry(null);
  // F8 §7: the key slots that differ from the saved copy, added and removed keys included.
  const unsavedSlots = new Set(state.selected_profile === null ? [] : state.marks.profiles[state.selected_profile]?.slots ?? []);

  function move(source: number, destination: number) {
    if (!editable || source === destination || !keys.has(source)) return;
    send({ name: 'move_key', source, destination });
    setCarry(null);
  }

  function select(slot: number) {
    if (!editable) return;
    onPick?.(slot);
    send({ name: 'select_key', slot });
  }

  // A drag belongs to one profile and one module page, like a carry (B192).
  const dragScope = `${scope}\n${state.expansion_page}`;
  const { drag, start, takeClick } = useKeyDrag(grid, dragScope, (slot) => editable && keys.has(slot), (source, destination) => {
    // A drop on a slot swaps and selects it; a drop off every slot selects the dragged key again.
    if (destination === null) select(source);
    else move(source, destination);
  });

  function caption(slot: number): string {
    if (isEncoder(slot)) return encoderCaption(slot);
    if (isChannel(slot)) return channelCaption(slot);
    return switchCaption(slot, model, keys.get(slot));
  }

  function spoken(slot: number): string {
    if (isEncoder(slot)) return encoderName(slot);
    if (isChannel(slot)) return `Module ${state.expansion_page + 1} ${channelCaption(slot)}`;
    return caption(slot);
  }

  const switchBlock: Block = {
    label: 'Keys', className: 'pad-keys', slots: switchOrder(visible, profile.landscape), columns: switchColumns(model, profile.landscape),
  };
  const encoders = visible.filter(isEncoder);
  const channels = visible.filter(isChannel);
  // The knob actions list down beside the pad; the channels run in one row along the module.
  // Owner round 2, items 30-33: one card per knob, its three actions under a drawn knob with its sensitivity.
  const knobBlocks: Block[] = ([1, 2] as const).flatMap((number) => {
    const slots = encoders.filter((slot) => encoderKnob(slot) === number);
    return slots.length ? [{ label: `Knob ${number} actions`, className: 'encoder-keys', slots, columns: 1 }] : [];
  });
  const stripShown = modules?.shown ?? true;
  // A hidden strip still owns the profile's module keys: a button says how many and shows it again.
  const moduleKeys = profile.keys.filter((key) => isChannel(key.slot)).length;
  const channelBlock: Block | null = channels.length && stripShown
    ? { label: 'Expansion channels', className: 'module-keys', slots: channels, columns: channels.length } : null;

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, block: Block, slot: number) {
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
    const target = plain ? arrowTarget(event.key, block.slots.indexOf(slot), block.slots.length, block.columns) : null;
    if (target !== null) {
      event.preventDefault();
      const next = block.slots[target];
      setFocusSlot(next);
      buttons.current.get(next)?.focus();
    } else if (plain && event.key.toLowerCase() === 'm' && !event.shiftKey) {
      event.preventDefault();
      if (!editable) return;
      setCarry(carry === slot || !keys.has(slot) ? null : slot);
    } else if (event.key === 'Escape' && carry !== null) {
      event.preventDefault();
      event.stopPropagation();
      setCarry(null);
    }
  }

  function onClick(slot: number, pointer: boolean) {
    if (takeClick()) return;
    if (pointer && carry === null && editable) onPointerPick?.(slot);
    // Enter, Space and a click drop a carried key on this slot (G18); on its own slot they put it down.
    if (carry !== null) {
      if (carry === slot) {
        setCarry(null);
        select(slot);
      } else {
        move(carry, slot);
      }
      return;
    }
    select(slot);
  }

  /**
   * One slot: a keycap on the pad, a knob action beside it or a channel on the module. A cap keeps its upright
   * place in the grid (`portraitCell`), so the whole pad turns for landscape while the list follows screen order.
   */
  function face(block: Block, slot: number, tabbable: boolean) {
    const key: KeyView | undefined = keys.get(slot);
    const nameless = !key?.name?.trim();
    // An unnamed key recedes like an unlit one when the profile dims unused keys (UA-6).
    const dim = profile.dim_unused && nameless;
    const selected = state.selected_key === slot;
    const cap = block === switchBlock;
    const target = drag?.destination === slot || (carry !== null && carry !== slot && focusSlot === slot);
    const unsaved = unsavedSlots.has(slot);
    const description = key ? (nameless ? 'no name' : key.label.replace(/\n/g, ' ')) : 'empty';
    const classes = [cap ? 'cap' : isEncoder(slot) ? 'knob-action' : 'channel', dim && 'dim', selected && 'selected',
      (drag?.source === slot || carry === slot) && 'dragged', target && 'drop-target', unsaved && 'key-unsaved',
      cut.has(slot) && 'name-cut'].filter(Boolean).join(' ');
    const cell = cap ? portraitCell(slot) : null;
    const style = {
      '--c': dim ? undefined : key?.background ?? profile.bg_color, '--t': dim ? undefined : key?.foreground,
      gridRow: cell?.row, gridColumn: cell?.column,
    } as CSSProperties;
    const action = isEncoder(slot) ? encoderAction(slot) : null;
    // A knob action shows what it does (its script's reading), not a name: the pad never shows one (owner 32).
    const knobText = key && action ? (hint?.(slot) || key.label.replace(/\n/g, ' ') || '(no name)') : null;
    const content = action ? <>
      <span className="knob-dir" title={encoderTitle(slot)}><Icon name={action.icon} />{action.verb}</span>
      {knobText !== null ? <span className="key-label">{knobText}</span> : <span className="empty-key" aria-hidden="true">+</span>}
      {key && key.problems > 0 && <span className="err key-err" aria-hidden="true">{key.problems}</span>}
      {target && <span className="move-mark" aria-hidden="true">move</span>}
    </> : <>
      <span className="key-number">{caption(slot)}</span>
      {key ? <span className="key-label">{nameless ? '(no name)' : key.label}
        {nameless && !isEncoder(slot) && key.name_line2 && <small>{key.name_line2}</small>}
      </span> : <span className="empty-key" aria-hidden="true">+</span>}
      {key && hint?.(slot) && <span className="key-hint" aria-hidden="true">{hint(slot)}</span>}
      {key && key.problems > 0 && <span className="err key-err" aria-hidden="true">{key.problems}</span>}
      {cut.has(slot) && <span className="cut-mark" aria-hidden="true" title="This name may be cut on the turned OLED" />}
      {target && <span className="move-mark" aria-hidden="true">{cap ? 'move\nhere' : 'move'}</span>}
    </>;
    return (
      <li key={slot} className={classes} data-slot={slot} style={style}>
        <button type="button" className="key-hit" aria-label={`${spoken(slot)}, ${description}`} aria-pressed={selected}
          aria-description={unsaved ? 'Unsaved changes' : undefined}
          aria-disabled={!editable || undefined} tabIndex={tabbable ? 0 : -1}
          ref={(element) => { if (element) buttons.current.set(slot, element); else buttons.current.delete(slot); }}
          onFocus={() => setFocusSlot(slot)}
          onPointerDown={(event) => start(slot, event)}
          onClick={(event) => onClick(slot, event.detail > 0)}
          onKeyDown={(event) => onKeyDown(event, block, slot)}>
          {cap ? <span className="cap-face">{content}</span> : action ? content : <><span className="swatch" />{content}</>}
        </button>
        {unsaved && <span className="unsaved-mark" aria-hidden="true" title="Unsaved changes" />}
      </li>
    );
  }

  /** The block's one Tab stop: the focused slot, else the selected key, else its first slot. */
  function tabStop(block: Block): number | undefined {
    for (const slot of [focusSlot, state.selected_key])
      if (slot !== null && block.slots.includes(slot)) return slot;
    return block.slots[0];
  }

  function list(block: Block) {
    const stop = tabStop(block);
    const style = block === switchBlock && profile.kd_color ? { '--kd': profile.kd_color } as CSSProperties : undefined;
    return (
      <ol className={block.className} aria-label={block.label} style={style}>
        {block.slots.map((slot) => face(block, slot, slot === stop))}
      </ol>
    );
  }

  const carried = carry !== null ? spoken(carry) : null;
  const pro = model !== 'dp20';
  const knob = state.selected_key !== null && isEncoder(state.selected_key) ? encoderKnob(state.selected_key) : null;
  // Owner issue 9: a turn leaves fewer letters a line, so the hint names the keys whose names may now be cut.
  const long = longNameKeys(state);
  const cut = new Set(long.map((key) => key.slot));
  const longNames = long.map((key) => `${caption(key.slot)} (${key.label.replace(/\n/g, ' ')})`);
  const nameWarning = landscapeNameWarning(longNames);
  return (
    <div className="profile-grid" ref={grid}>
      {/* The OLED and the profile list show the name; the heading names the pad for a screen reader. */}
      <h2 className="sr-only">{profile.name}</h2>
      <div className="grid-heading pad-tools">
        {/* Two states only: upright and a quarter turn left, the two config.txt can store (KY-16). */}
        <UiButton render={<Button icon="rotate" className="rotate small" />} focusableWhenDisabled disabled={!editable}
          aria-pressed={profile.landscape} title="Turn the pad a quarter to the left"
          onClick={() => send({ name: 'set_landscape', value: !profile.landscape })}>
          Rotate
        </UiButton>
      </div>
      <p className="grid-hint" aria-live="polite">
        {carried ? `Moving ${carried}: pick a slot and press Enter to swap, Esc to cancel.`
          : drag ? 'Drop on a slot to swap the two keys.'
          : nameWarning ? <span className="name-fit-warn" title={longNames.join(', ')}><Icon name="warning" />{nameWarning}</span>
          : state.selected_key === null ? 'Select a key. Click to edit, drag to rearrange (keyboard: arrows, Enter, M to move).'
          : 'Click to edit, drag to rearrange (keyboard: arrows, Enter, M to move).'}
      </p>
      {/* The pad as hardware (F18 R4). Its size follows this area, never the selection or the hint. */}
      <div className="pad-area" data-model={pro ? 'pro' : 'dp20'} data-landscape={profile.landscape || undefined}>
        <div className="pad-scene">
          <div className="rig">
            <div className="pad-wrap">
              <div className="device" role="group" aria-label={pro ? 'duckyPad Pro' : 'duckyPad 2020'}>
                {list(switchBlock)}
                <PadSide pro={pro} name={profile.name} knob={knob} />
              </div>
            </div>
            {knobBlocks.length > 0 && (
              <div className="knobs">
                {knobBlocks.map((block, at) => {
                  const upper = at === 0;
                  const sensitive = upper ? profile.upper_halfstep : profile.lower_halfstep;
                  return (
                    <section key={block.label} className="knob-card" aria-label={`Knob ${at + 1}`} data-on={knob === at + 1 || undefined}>
                      <div className="knob-head">
                        <span className="knob-dial" aria-hidden="true"><span /></span>
                        <span className="knob-name">Knob {at + 1}<small>{upper ? 'Upper' : 'Lower'}</small></span>
                        <label className="switch knob-sens" title="Double this knob's sensitivity: only for smooth encoders">
                          <Switch className="track" checked={sensitive} disabled={!editable}
                            aria-label={`Increase ${upper ? 'upper' : 'lower'} encoder sensitivity`}
                            onCheckedChange={(next) => send({ name: 'set_halfstep',
                              upper: upper ? next === true : profile.upper_halfstep, lower: upper ? profile.lower_halfstep : next === true })}>
                            <SwitchThumb className="thumb" />
                          </Switch>
                          <span aria-hidden="true">Sensitive</span>
                        </label>
                      </div>
                      {list(block)}
                    </section>
                  );
                })}
              </div>
            )}
          </div>
          {channelBlock && (
            <section className="expansion">
              <div className="module-heading">
                <h3>Expansion module {state.expansion_page + 1}</h3>
                <UiButton render={<Button icon="left" />} focusableWhenDisabled disabled={!editable} aria-label="Previous module"
                  aria-keyshortcuts="[" title="Previous module ([)"
                  onClick={() => send({ name: 'turn_page', direction: 'previous' })} />
                <UiButton render={<Button icon="right" />} focusableWhenDisabled disabled={!editable} aria-label="Next module"
                  aria-keyshortcuts="]" title="Next module (])"
                  onClick={() => send({ name: 'turn_page', direction: 'next' })} />
                {modules && (
                  <Button tier="quiet" className="small" title="Hide the expansion module strip (Settings shows it again)"
                    onClick={() => modules.choose(false)}>Hide</Button>
                )}
              </div>
              {list(channelBlock)}
            </section>
          )}
          {/* Owner issue 23: a hidden strip leaves this in its place, whether or not the modules have keys. */}
          {channels.length > 0 && !stripShown && modules && (
            <Button tier="quiet" icon="eye" className="small show-modules" title="Show the expansion module strip under the pad"
              onClick={() => modules.choose(true)}>
              {moduleKeys > 0 ? `Show expansion modules (${moduleKeys} ${moduleKeys === 1 ? 'key' : 'keys'})` : 'Show expansion modules'}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
