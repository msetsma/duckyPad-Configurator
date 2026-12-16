// F19: the action builder, the first view of the inspector's Key tab (direction D). Tiles pick an action; its form
// shows the duckyScript it writes, and Add puts those lines after the script or Replace puts them in its place. The
// last tile opens the script itself, so raw duckyScript is always one click away.
import { useState } from 'react';
import { Button } from '../Button';
import type { Keywords, ScriptTab } from '../generated/core-protocol';
import { Icon, type IconName } from '../icons';
import { ACTIONS, offeredKinds, readAction, startAction, writeAction, type Action, type ActionKind } from './actions';
import { DelayForm, MediaForm, MouseForm, ProfileForm, ShortcutForm, TextForm } from './ActionForms';

const ICONS: Record<ActionKind, IconName> = {
  shortcut: 'keyboard', text: 'text', media: 'media', mouse: 'mouse', delay: 'delay', profile: 'layers', oled: 'oled',
};

const TAB_NAMES: Record<ScriptTab, string> = { press: 'On Press', release: 'On Release' };

/** What Add and Replace hand to the inspector: the lines, and the name a new key gets when the slot is empty. */
export interface BuiltLines {
  lines: string;
  replace: boolean;
  name: string;
}

interface ActionBuilderProps {
  keywords: Keywords;
  /** The shown script when the builder mounts: a script one form writes opens in that form. */
  script: string;
  tab: ScriptTab;
  /** The profiles a Switch profile action can go to: every profile but the shown one. */
  profiles: readonly string[];
  disabled: boolean;
  /** F24: the action the builder opens with (a command bar entry); else the one the script reads as, if any. */
  start?: ActionKind;
  onWrite: (built: BuiltLines) => void;
  onRaw: () => void;
}

export function ActionBuilder({ keywords, script, tab, profiles, disabled, start, onWrite, onRaw }: ActionBuilderProps) {
  const [action, setAction] = useState<Action | null>(() => (start ? startAction(start, keywords, profiles) : readAction(script, keywords)));
  const lines = action && writeAction(action, keywords);
  const write = (replace: boolean) => {
    if (action && lines) onWrite({ lines, replace, name: ACTIONS[action.kind].short });
  };
  return (
    <section className="builder" aria-label="Action builder">
      <div className="builder-label">Add an action<small>Writes the duckyScript for you</small></div>
      <div className={action ? 'tiles folded' : 'tiles'} role="group" aria-label="Actions">
        {offeredKinds(keywords).map((kind) => (
          <button key={kind} type="button" className="tile" aria-pressed={action?.kind === kind} title={ACTIONS[kind].label}
            disabled={disabled} onClick={() => setAction(action?.kind === kind ? action : startAction(kind, keywords, profiles))}>
            <span className="tile-icon"><Icon name={ICONS[kind]} /></span><span className="tile-label">{ACTIONS[kind].label}</span>
          </button>
        ))}
        <button type="button" className="tile" title="duckyScript" onClick={onRaw}>
          <span className="tile-icon"><Icon name="code" /></span><span className="tile-label">duckyScript</span>
        </button>
      </div>
      {action && (
        <div className="builder-card" role="group" aria-label={ACTIONS[action.kind].label}>
          <div className="builder-head">
            <span className="tile-icon"><Icon name={ICONS[action.kind]} /></span>
            <div><h4>{ACTIONS[action.kind].label}</h4><p>{ACTIONS[action.kind].sub}</p></div>
            <Button tier="quiet" icon="x" className="icon-only small" aria-label="Back to all actions" title="Back to all actions"
              onClick={() => setAction(null)} />
          </div>
          <div className="builder-form">
            <Form action={action} keywords={keywords} profiles={profiles} disabled={disabled} onChange={setAction} />
          </div>
          <div className="builder-out">
            <small>duckyScript it writes</small>
            <code data-partial={lines ? undefined : ''} aria-label="duckyScript it writes">{lines ?? 'Fill in the form above'}</code>
          </div>
          <div className="builder-acts">
            <Button tier="primary" disabled={disabled || !lines} onClick={() => write(false)}>Add to {TAB_NAMES[tab]}</Button>
            <Button disabled={disabled || !lines} onClick={() => write(true)}>Replace script</Button>
          </div>
        </div>
      )}
    </section>
  );
}

function Form({ action, keywords, profiles, disabled, onChange }: {
  action: Action; keywords: Keywords; profiles: readonly string[]; disabled: boolean; onChange: (action: Action) => void;
}) {
  const props = { keywords, disabled, onChange };
  switch (action.kind) {
    case 'shortcut': return <ShortcutForm action={action} {...props} />;
    case 'text': return <TextForm action={action} label="Words to type" {...props} />;
    case 'oled': return <TextForm action={action} label="Words on the screen" {...props} />;
    case 'media': return <MediaForm action={action} {...props} />;
    case 'mouse': return <MouseForm action={action} {...props} />;
    case 'delay': return <DelayForm action={action} {...props} />;
    case 'profile': return <ProfileForm action={action} profiles={profiles} {...props} />;
  }
}
