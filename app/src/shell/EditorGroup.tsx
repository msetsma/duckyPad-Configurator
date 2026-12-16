// F24 B2: one editor group: its tab bar (preview tabs in italics, a dot for unsaved changes, red for problems) over
// the shown tab. Only the focused group's tab of the selected key, or its header tab, is live (`KeyPane.tsx`); the
// others look the same, read-only.
import { useState, type DragEvent, type KeyboardEvent, type PointerEvent } from 'react';
import type { Command, ScriptTab } from '../generated/core-protocol';
import { Button } from '../Button';
import { Icon } from '../icons';
import type { EditorEnv } from './editorEnv';
import type { EditorTab, Group, SplitDirection } from './editorGroups';
import type { SplitSide } from './editorLayout';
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
  /** Shows tab `tab` and focuses the group; `then` runs on its key after the selection, on side `side`. */
  onActivate: (tab: number, then?: readonly Command[], side?: ScriptTab) => void;
  onPin: (tab: number) => void;
  onClose: (tab: number) => void;
  onSplit: (direction: SplitDirection) => void;
  onCloseGroup: () => void;
  /** A tab of group `from` was dropped on this group (owner issue 1). */
  onDropTab: (from: number, tab: number) => void;
  /** A tab of group `from` was dropped on an edge of this group: a new group there takes it (owner round 2, item 42). */
  onDropSplit: (from: number, tab: number, direction: SplitDirection, side: SplitSide) => void;
}

/** Where a dragged tab would land in a group: its middle (into the group) or an edge (a new group there). */
type DropZone = 'center' | 'left' | 'right' | 'top' | 'bottom';

/** VS Code's drop zones: the outer third along each edge splits, the middle moves the tab into the group. */
function dropZone(event: DragEvent<HTMLElement>, box: DOMRect): DropZone {
  const x = (event.clientX - box.left) / box.width;
  const y = (event.clientY - box.top) / box.height;
  const edges: [DropZone, number][] = [['left', x], ['right', 1 - x], ['top', y], ['bottom', 1 - y]];
  const [zone, distance] = edges.reduce((best, edge) => (edge[1] < best[1] ? edge : best));
  return distance < 0.3 ? zone : 'center';
}

const SPLIT_OF: Record<Exclude<DropZone, 'center'>, [SplitDirection, SplitSide]> = {
  left: ['right', 'before'], right: ['right', 'after'], top: ['down', 'before'], bottom: ['down', 'after'],
};

/** The drag data of an editor tab: its group and place. */
const TAB_DRAG = 'application/x-duckypad-editor-tab';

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

export function EditorGroup({ env, group, index, count, focused, canSplit, onActivate, onPin, onClose, onSplit, onCloseGroup,
  onDropTab, onDropSplit }: EditorGroupProps) {
  const [dropping, setDropping] = useState<DropZone | null>(null);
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
  else if (tab.kind === 'header') body = live ? <LiveHeader env={env} /> : <StaleHeader env={env} />;
  else body = live ? <LiveKey key={`${tab.profile}\u0000${tab.slot}`} env={env} tab={tab} />
    : <StaleKey env={env} tab={tab} focus={(then, side) => onActivate(group.active, then, side)} />;
  const locked = env.busy || env.pending || !env.state.editable;
  // Owner issue 3: one press anywhere in a group that is not focused focuses it, but for its own controls: a tab
  // (it shows that tab), a tab's close and the group's tools, and the mirror's toggles (they focus it and apply).
  const onPointerDown = (event: PointerEvent<HTMLElement>) => {
    if (focused || !tab || locked || (event.target as Element).closest('[role=tab], .tab-tools, .mirror button')) return;
    onActivate(group.active);
  };
  // Owner issue 1 and round 2 item 42: a tab dragged onto a group's tabs or middle moves there; onto an edge of its
  // body it opens a new group on that side. The palette's "Move editor into next group" does it without a pointer.
  const dragged = (event: DragEvent) => event.dataTransfer.types.includes(TAB_DRAG);
  const zoneOf = (event: DragEvent<HTMLElement>): DropZone => {
    const body = (event.currentTarget as HTMLElement).querySelector('.group-body');
    const inBody = body?.contains(event.target as Node);
    return inBody && body ? dropZone(event, body.getBoundingClientRect()) : 'center';
  };
  const onDragOver = (event: DragEvent<HTMLElement>) => {
    if (!dragged(event) || locked) return;
    const zone = zoneOf(event);
    if (zone !== 'center' && !canSplit) return setDropping(null);
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    setDropping(zone);
  };
  const onDrop = (event: DragEvent<HTMLElement>) => {
    const zone = dropping;
    setDropping(null);
    if (!dragged(event) || locked || !zone) return;
    event.preventDefault();
    const [from, at] = event.dataTransfer.getData(TAB_DRAG).split(':').map(Number);
    if (!Number.isInteger(from) || !Number.isInteger(at)) return;
    if (zone === 'center') { if (from !== index) onDropTab(from, at); return; }
    onDropSplit(from, at, ...SPLIT_OF[zone]);
  };

  return (
    <section className={['group', focused && 'focused', header && 'is-header'].filter(Boolean).join(' ')}
      aria-label={name} data-live={live || undefined} onPointerDown={onPointerDown} onDragOver={onDragOver}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDropping(null); }}
      onDrop={onDrop}>
      {dropping && <div className="drop-zone" data-zone={dropping} aria-hidden="true" />}
      <div className="tabs">
        <div className="tab-strip" role="tablist" aria-label={`${name} tabs`}>
          {group.tabs.map((item, at) => {
            const classes = ['tab', item.preview && 'preview', tabProblems(env, item) && 'bad'].filter(Boolean).join(' ');
            const title = item.kind === 'header' ? 'User header' : `${keyTitle(env, item.profile, item.slot)}, ${item.profile}`;
            return (
              <div key={item.kind === 'header' ? 'header' : `${item.profile}\u0000${item.slot}`} role="tab" className={classes}
                aria-selected={at === group.active} tabIndex={at === group.active ? 0 : -1} draggable={!locked}
                onDragStart={(event) => { event.dataTransfer.setData(TAB_DRAG, `${index}:${at}`); event.dataTransfer.effectAllowed = 'move'; }}
                onDragEnd={() => setDropping(null)}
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
            aria-keyshortcuts="Control+\" title="Split editor right (Ctrl+\)" onClick={() => onSplit('right')}><Icon name="split" /></Button>
          <Button tier="quiet" className="icon-only small" disabled={!canSplit || !tab} aria-label="Split editor down"
            aria-keyshortcuts="Control+Shift+\" title="Split editor down (Ctrl+Shift+\)" onClick={() => onSplit('down')}>
            <Icon name="splitDown" /></Button>
          {count > 1 && <Button tier="quiet" className="icon-only small" aria-label={`Close ${name}`} title={`Close ${name}`}
            onClick={onCloseGroup}><Icon name="x" /></Button>}
        </div>
      </div>
      <div className="group-body">
        {body}
      </div>
    </section>
  );
}
