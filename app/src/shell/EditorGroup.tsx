// F24 B2: one editor group: its tab bar (preview tabs in italics, a dot for unsaved changes, red for problems) over
// the shown tab. Only the focused group's tab of the selected key, or its header tab, is live (`KeyPane.tsx`).
import type { KeyboardEvent } from 'react';
import { Button } from '../Button';
import { Icon } from '../icons';
import type { EditorEnv } from './editorEnv';
import type { EditorTab, Group } from './editorGroups';
import { LiveHeader, StaleHeader } from './HeaderPane';
import { keyTitle, LiveKey, StaleKey } from './KeyPane';

/** Whether `tab` is the selected key, the one the core edits. */
export function isSelected(env: EditorEnv, tab: EditorTab | null): boolean {
  const { state } = env;
  return tab?.kind === 'key' && !!state.key_editor && state.profile?.name === tab.profile && state.selected_key === tab.slot;
}

interface EditorGroupProps {
  env: EditorEnv;
  group: Group;
  index: number;
  count: number;
  focused: boolean;
  canSplit: boolean;
  onActivate: (tab: number) => void;
  onPin: (tab: number) => void;
  onClose: (tab: number) => void;
  onSplit: () => void;
  onCloseGroup: () => void;
}

function TabLabel({ env, tab }: { env: EditorEnv; tab: EditorTab }) {
  if (tab.kind === 'header') {
    return <><span className="label">User header</span>
      {env.state.marks.header && <span className="unsaved-mark tab-dot" aria-hidden="true" />}</>;
  }
  const { state } = env;
  const row = state.profile_names.indexOf(tab.profile);
  const unsaved = row >= 0 && !!state.marks.profiles[row]?.slots.includes(tab.slot);
  return <>
    <span className="label">{keyTitle(env, tab.profile, tab.slot)}</span>
    <span className="where">{tab.profile}</span>
    {unsaved && <span className="unsaved-mark tab-dot" aria-hidden="true" />}
  </>;
}

function tabProblems(env: EditorEnv, tab: EditorTab): boolean {
  if (tab.kind === 'header') return !!env.state.header_check && !env.state.header_check.ok;
  return !!env.keys.get(tab.profile)?.find((key) => key.slot === tab.slot)?.problems;
}

export function EditorGroup({ env, group, index, count, focused, canSplit, onActivate, onPin, onClose, onSplit, onCloseGroup }: EditorGroupProps) {
  const tab = group.tabs[group.active] ?? null;
  const header = tab?.kind === 'header';
  const live = focused && (header || isSelected(env, tab));
  const name = count > 1 ? `Editor group ${index + 1}` : 'Editor';

  function onTabKey(event: KeyboardEvent<HTMLDivElement>, at: number) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onActivate(at);
    } else if (event.key === 'Delete') {
      event.preventDefault();
      onClose(at);
    } else if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      const tabs = [...event.currentTarget.parentElement!.querySelectorAll<HTMLElement>('[role=tab]')];
      tabs[(at + (event.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]?.focus();
    }
  }

  let body;
  if (!tab) body = <div className="blank"><p>Select a key on the pad, or open the user header.</p></div>;
  else if (tab.kind === 'header') body = live ? <LiveHeader env={env} /> : <StaleHeader env={env} onEdit={() => onActivate(group.active)} />;
  else body = live ? <LiveKey key={`${tab.profile}\u0000${tab.slot}`} env={env} tab={tab} />
    : <StaleKey env={env} tab={tab} onEdit={() => onActivate(group.active)} />;

  return (
    <section className={['group', focused && 'focused', header && 'is-header'].filter(Boolean).join(' ')} aria-label={name}
      data-live={live || undefined}>
      <div className="tabs">
        <div className="tab-strip" role="tablist" aria-label={`${name} tabs`}>
          {group.tabs.map((item, at) => {
            const classes = ['tab', item.preview && 'preview', tabProblems(env, item) && 'bad'].filter(Boolean).join(' ');
            const title = item.kind === 'header' ? 'User header' : `${keyTitle(env, item.profile, item.slot)}, ${item.profile}`;
            return (
              <div key={item.kind === 'header' ? 'header' : `${item.profile}\u0000${item.slot}`} role="tab" className={classes}
                aria-selected={at === group.active} tabIndex={at === group.active ? 0 : -1}
                title={item.preview ? `${title} (preview: double-click to keep it)` : title}
                onClick={() => onActivate(at)} onDoubleClick={() => onPin(at)}
                onAuxClick={(event) => { if (event.button === 1) onClose(at); }} onKeyDown={(event) => onTabKey(event, at)}>
                <TabLabel env={env} tab={item} />
                <button type="button" className="x" tabIndex={-1} aria-label={`Close ${title}`}
                  onClick={(event) => { event.stopPropagation(); onClose(at); }}>
                  <Icon name="x" />
                </button>
              </div>
            );
          })}
        </div>
        <div className="tab-tools">
          <Button tier="quiet" className="icon-only small" disabled={!canSplit || !tab} aria-label="Split editor"
            aria-keyshortcuts="Control+\" title="Split editor (Ctrl+\)" onClick={onSplit}><Icon name="split" /></Button>
          {count > 1 && <Button tier="quiet" className="icon-only small" aria-label={`Close ${name}`} title={`Close ${name}`}
            onClick={onCloseGroup}><Icon name="x" /></Button>}
        </div>
      </div>
      <div className="group-body" onPointerDown={() => { if (!focused && tab) onActivate(group.active); }}>
        {body}
      </div>
    </section>
  );
}
