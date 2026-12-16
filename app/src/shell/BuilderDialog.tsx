// F24 B2: the action builder (F19) and the snippet library, opened from the key strip's Add action and key menu and
// from the command bar (Ctrl+K), in place of the inspector's tabs. The builder writes into the selected key.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { ActionBuilder, type BuiltLines } from '../builder/ActionBuilder';
import type { ActionKind } from '../builder/actions';
import { writeLines } from '../builder/writeLines';
import { Button } from '../Button';
import { textTarget } from '../editor/pendingText';
import type { RenameKey } from '../generated/core-protocol';
import { historyKey, inTextBox, REDO, UNDO } from '../history';
import { SnippetLibrary } from '../SnippetLibrary';
import type { EditorEnv } from './editorEnv';

/**
 * Writes the builder's lines into the selected key: a key's script takes them as an edit of its box; an empty slot
 * becomes a key named for the action first. A name typed for the slot that the core may not hold yet goes again after
 * the builder's, so it wins (B197); when its first line is empty the core ignores it and the builder's name stays.
 */
export function writeBuilt(env: EditorEnv, { lines, replace, name }: BuiltLines): void {
  const { state, text, send, scriptBox } = env;
  const editor = state.key_editor;
  const index = state.selected_profile;
  if (!editor || index === null) return;
  if (editor.exists) {
    if (scriptBox.current) {
      writeLines(scriptBox.current, lines, replace);
      scriptBox.current.focus();
    }
    return;
  }
  const named: RenameKey = { name: 'rename_key', profile: index, slot: editor.slot, text: name };
  const typed = text.pending.latest(textTarget(named));
  env.cursor.current = { at: 'end', after: env.generation };
  void send([
    named,
    ...(typed ? [typed] : []),
    { name: 'store_script', profile: index, slot: editor.slot, tab: state.tab, text: lines },
    { name: 'check_script' },
  ]);
}

export function BuilderDialog({ env, start, onClose }: { env: EditorEnv; start?: ActionKind; onClose: () => void }) {
  const { state, keywords } = env;
  const editor = state.key_editor;
  const index = state.selected_profile;
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question builder-dialog">
        <DialogTitle>Add an action</DialogTitle>
        {keywords && editor && index !== null ? (
          <ActionBuilder keywords={keywords} script={editor.exists ? editor.script : ''} tab={state.tab} start={start}
            profiles={state.profile_names.filter((_, row) => row !== index)}
            disabled={env.busy || !state.editable || (!editor.exists && env.pending)}
            onWrite={(built) => { onClose(); writeBuilt(env, built); }}
            onRaw={() => { onClose(); env.scriptBox.current?.focus(); }} />
        ) : <p className="inspector-hint">Select a key on the pad first.</p>}
        <div className="question-actions">
          <DialogClose render={<Button />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** The snippet library. It is not modal, so it stays open while the user picks a key in another profile. */
export function SnippetsDialog({ env, onClose }: { env: EditorEnv; onClose: () => void }) {
  return (
    <Dialog open modal={false} onOpenChange={(open) => { if (!open) onClose(); }}>
      {/* Ctrl+Z on its buttons undoes the last insert or paste, as anywhere: the library works beside the pad. */}
      <DialogContent className="question snippets-dialog" initialFocus="content" data-modeless=""
        onKeyDown={(event) => {
          const which = historyKey(event);
          if (!which || !env.state.history[which] || inTextBox(event.target)) return;
          event.preventDefault();
          if (!env.busy && !env.pending) void env.send(which === 'undo' ? UNDO : REDO);
        }}>
        <DialogTitle>Snippets</DialogTitle>
        <SnippetLibrary state={env.state} locked={env.busy || env.pending} send={env.send} />
        <div className="question-actions">
          <DialogClose render={<Button />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}
