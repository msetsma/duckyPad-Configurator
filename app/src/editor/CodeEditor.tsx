// A plain CodeMirror 6 text box for duckyScript (D18): line numbers, no wrapping (owner decision
// 6.13), tab width 2, undo and redo, and the checked error line marked. No syntax highlighting
// and no other language tooling (D9); CodeMirror extensions can add that later without a rewrite
// (S14, F1). The text is uncontrolled: the parent mounts a new editor (a `key`) for each key and
// tab, so the undo history never reaches another key's text (KY-27).
import { defaultKeymap, history, historyKeymap, redo, redoDepth, selectAll, undo, undoDepth } from '@codemirror/commands';
import { Compartment, EditorState, RangeSet, StateEffect, StateField, type Extension } from '@codemirror/state';
import {
  Decoration, type DecorationSet, EditorView, GutterMarker, gutterLineClass, keymap, lineNumbers,
} from '@codemirror/view';
import { Menu, MenuContent, MenuContextTrigger, MenuItem, MenuSeparator } from '@ui-sdk/react/menu';
import { useEffect, useRef, useState } from 'react';
import type { EditorCheck } from '../generated/core-protocol';

const setErrorLine = StateEffect.define<number | null>();

class ErrorGutterMarker extends GutterMarker {
  override elementClass = 'cm-error-gutter';
}
const ERROR_GUTTER = new ErrorGutterMarker();
const ERROR_LINE = Decoration.line({ class: 'cm-error-line' });

/** The marked line (from 1) as a line decoration; it moves with edits above it. */
const errorLine = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(marks, tr) {
    let next = marks.map(tr.changes);
    for (const effect of tr.effects) {
      if (!effect.is(setErrorLine)) continue;
      const line = effect.value;
      next = line !== null && line >= 1 && line <= tr.state.doc.lines
        ? Decoration.set([ERROR_LINE.range(tr.state.doc.line(line).from)])
        : Decoration.none;
    }
    return next;
  },
  provide: (field) => [
    EditorView.decorations.from(field),
    // A gutter mark too, so forced colours (no backgrounds) still show the line (WN-12).
    gutterLineClass.compute([field], (state) => {
      const marks: ReturnType<typeof ERROR_GUTTER.range>[] = [];
      state.field(field).between(0, state.doc.length, (from) => void marks.push(ERROR_GUTTER.range(from)));
      return RangeSet.of(marks);
    }),
  ],
});

export interface CodeEditorProps {
  /** The text box's accessible name. */
  label: string;
  /** The text when the editor mounts; later changes come from the user only. */
  initialText: string;
  /**
   * The core's last check. Each check (a new object with each state) marks its line again, so a
   * mark that moved with edits above it goes back to the line the check names.
   */
  check: EditorCheck | null;
  readOnly: boolean;
  autoFocus?: boolean;
  onChange: (text: string) => void;
  /** Escape in the text box (keyboard users leave the box with it, D10); unset lets Escape through. */
  onEscape?: () => void;
  /** The editor once made, and null when it goes: the action builder (F19) writes its lines through it. */
  onView?: (view: EditorView | null) => void;
}

export function CodeEditor({ label, initialText, check, readOnly, autoFocus, onChange, onEscape, onView }: CodeEditorProps) {
  const host = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<EditorView | null>(null);
  const editable = useRef(new Compartment());
  const scrolledTo = useRef<number | null>(null);
  const handlers = useRef({ onChange, onEscape, onView });
  handlers.current = { onChange, onEscape, onView };

  useEffect(() => {
    const extensions: Extension[] = [
      lineNumbers(),
      history(),
      errorLine,
      EditorState.tabSize.of(2),
      editable.current.of(readOnlyExtension(readOnly)),
      EditorView.contentAttributes.of({ 'aria-label': label }),
      keymap.of([
        { key: 'Escape', run: () => (handlers.current.onEscape ? (handlers.current.onEscape(), true) : false) },
        ...defaultKeymap,
        ...historyKeymap,
      ]),
      EditorView.updateListener.of((update) => {
        if (update.docChanged) handlers.current.onChange(update.state.doc.toString());
      }),
    ];
    const next = new EditorView({ parent: host.current!, state: EditorState.create({ doc: initialText, extensions }) });
    setView(next);
    handlers.current.onView?.(next);
    if (autoFocus) next.focus();
    return () => {
      handlers.current.onView?.(null);
      next.destroy();
    };
    // Made once: the parent remounts the editor for another key or tab.
  }, []);

  useEffect(() => {
    view?.dispatch({ effects: editable.current.reconfigure(readOnlyExtension(readOnly)) });
  }, [view, readOnly]);

  useEffect(() => {
    if (!view) return;
    const line = check && !check.ok ? check.line : null;
    const effects: StateEffect<unknown>[] = [setErrorLine.of(line)];
    // Scroll a newly marked line into view (WN-18, WN-22); not again with every state.
    if (line !== null && line !== scrolledTo.current && line >= 1 && line <= view.state.doc.lines)
      effects.push(EditorView.scrollIntoView(view.state.doc.line(line).from, { y: 'nearest' }));
    scrolledTo.current = line;
    view.dispatch({ effects });
  }, [view, check]);

  return (
    <EditMenu view={view} disabled={readOnly}>
      <div className="code-editor" ref={host} />
    </EditMenu>
  );
}

function readOnlyExtension(readOnly: boolean): Extension {
  return [EditorState.readOnly.of(readOnly), EditorView.editable.of(!readOnly)];
}

type EditAction = 'cut' | 'copy' | 'paste' | 'delete' | 'undo' | 'redo' | 'select-all';

/** The right-click menu of a text box (S11): Cut, Copy and Delete need a selection, Paste a text on the clipboard. */
function EditMenu({ view, disabled, children }: { view: EditorView | null; disabled: boolean; children: React.ReactNode }) {
  const [clipboard, setClipboard] = useState<string | null>(null);
  const [, setOpenCount] = useState(0);
  const selected = view ? view.state.selection.ranges.some((range) => !range.empty) : false;

  async function onOpen(open: boolean): Promise<void> {
    if (!open) return;
    setOpenCount((n) => n + 1); // read the selection again
    try {
      setClipboard(await navigator.clipboard.readText());
    } catch {
      setClipboard(null); // unknown: Paste stays on and may fail quietly
    }
  }

  async function act(action: EditAction): Promise<void> {
    if (!view) return;
    const text = view.state.sliceDoc(view.state.selection.main.from, view.state.selection.main.to);
    switch (action) {
      case 'cut':
        await navigator.clipboard.writeText(text).catch(() => {});
        view.dispatch(view.state.replaceSelection(''), { userEvent: 'delete.cut' });
        break;
      case 'copy':
        await navigator.clipboard.writeText(text).catch(() => {});
        break;
      case 'paste': {
        const pasted = await navigator.clipboard.readText().catch(() => null);
        if (pasted) view.dispatch(view.state.replaceSelection(pasted), { userEvent: 'input.paste' });
        break;
      }
      case 'delete':
        view.dispatch(view.state.replaceSelection(''), { userEvent: 'delete.selection' });
        break;
      case 'undo':
        undo(view);
        break;
      case 'redo':
        redo(view);
        break;
      case 'select-all':
        selectAll(view);
        break;
    }
    view.focus();
  }

  const item = (value: EditAction, label: string, off = false) => (
    <MenuItem value={value} disabled={off}>{label}</MenuItem>
  );
  return (
    <Menu onAction={(value) => act(value as EditAction)} onOpenChange={(open) => void onOpen(open)}>
      <MenuContextTrigger className="code-editor-frame" disabled={disabled || !view}>{children}</MenuContextTrigger>
      <MenuContent className="profile-menu">
        {item('cut', 'Cut', !selected)}
        {item('copy', 'Copy', !selected)}
        {item('paste', 'Paste', clipboard === '')}
        {item('delete', 'Delete', !selected)}
        <MenuSeparator />
        {item('undo', 'Undo', !view || undoDepth(view.state) === 0)}
        {item('redo', 'Redo', !view || redoDepth(view.state) === 0)}
        <MenuSeparator />
        {item('select-all', 'Select All')}
      </MenuContent>
    </Menu>
  );
}
