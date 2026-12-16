// F24 B2: the editor area, which owns the screen: the editor groups side by side (Ctrl+\ splits, up to three) or one
// over the other (Ctrl+Shift+\, owner issue 2; Ctrl+W closes the tab) over the Problems panel (Ctrl+Shift+M). With
// nothing loaded it shows the empty screen.
import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react';
import { dialogOpen } from '../pageDialog';
import { placeCursor, type EditorEnv } from './editorEnv';
import { EditorGroup } from './EditorGroup';
import { EditorLayoutView } from './EditorLayoutView';
import { MAX_GROUPS } from './editorGroups';
import type { Panes } from './panes';
import { PANE_LIMITS } from './panes';
import { ProblemsPanel } from './ProblemsPanel';
import { Splitter } from './Splitter';
import type { EditorGroups } from './useEditorGroups';

interface EditorAreaProps {
  env: EditorEnv | null;
  editor: EditorGroups;
  panes: Panes;
  /** The empty screen (`EmptyState`), while nothing is loaded. */
  empty: ReactNode;
}

/** Ctrl (Cmd on macOS) with `key` and no other modifier but `shift`. Backslash goes by its key's place: Shift+\ types |. */
function chord(event: KeyboardEvent, key: string, shift = false): boolean {
  const pressed = key === '\\' && event.code === 'Backslash' ? '\\' : event.key.toLowerCase();
  return (event.ctrlKey || event.metaKey) && !event.altKey && event.shiftKey === shift && pressed === key;
}

function useEditorKeys(enabled: boolean, editor: EditorGroups, panes: Panes) {
  const latest = useRef({ enabled, editor, panes });
  latest.current = { enabled, editor, panes };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const { enabled: on, editor: groups, panes: sizes } = latest.current;
      if (event.defaultPrevented || event.isComposing || dialogOpen()) return;
      if (chord(event, 'm', true)) sizes.toggleProblems();
      else if (!on) return;
      else if (chord(event, '\\')) groups.split('right');
      else if (chord(event, '\\', true)) groups.split('down');
      else if (chord(event, 'w')) groups.closeActive();
      else return;
      event.preventDefault();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
}

export function EditorArea({ env, editor, panes, empty }: EditorAreaProps) {
  const loaded = !!env && env.state.connection !== 'none';
  useEditorKeys(loaded, editor, panes);
  if (!env || !loaded) return <main className="main editor-area"><div className="blank empty-host">{empty}</div></main>;

  const { groups } = editor;
  const { state } = env;
  const focusedTab = groups.list[groups.focus]?.tabs[groups.list[groups.focus].active];
  const locked = env.busy || env.pending || !state.editable;
  const { sizes } = panes;
  return (
    <main className="main editor-area" style={{ '--problems': `${sizes.problems}px` } as CSSProperties}>
      <div className="groups">
        <EditorLayoutView layout={groups.layout} onResize={editor.resize} group={(index) => {
          const group = groups.list[index];
          return group && (
            <EditorGroup env={env} group={group} index={index} count={groups.list.length} focused={index === groups.focus}
              canSplit={groups.list.length < MAX_GROUPS}
              onActivate={(tab, then, side) => editor.activate(index, tab, then, side)} onPin={(tab) => editor.pin(index, tab)}
              onClose={(tab) => editor.close(index, tab)} onSplit={editor.split} onCloseGroup={() => editor.closeGroup(index)}
              onDropTab={(from, tab) => editor.move(from, tab, index)}
              onDropSplit={(from, tab, direction, side) => editor.moveToSplit(from, tab, index, direction, side)} />
          );
        }} />
      </div>
      <ProblemsPanel state={state} open={sizes.problemsOpen} onToggle={() => panes.toggleProblems()}
        header={focusedTab?.kind === 'header'} disabled={locked}
        go={(commands, cursor) => {
          env.cursor.current = cursor && { ...cursor, after: env.generation };
          void env.send(commands);
        }}
        toLine={(line) => { if (env.scriptBox.current) placeCursor(env.scriptBox.current, { at: 'line', line }); }}
        openHeader={editor.openHeader}
        splitter={<Splitter orientation="h" label="Problems panel size" value={sizes.problems} min={PANE_LIMITS.problems[0]}
          max={PANE_LIMITS.problems[1]} direction={-1} onResize={(value) => panes.resize('problems', value)}
          onReset={() => panes.reset('problems')} />} />
    </main>
  );
}
