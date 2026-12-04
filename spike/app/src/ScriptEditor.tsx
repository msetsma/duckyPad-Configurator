// CodeMirror 6, plain text (D9): no language support. One line decoration marks the compiler's error line.
import { useEffect, useRef } from 'react';
import { EditorState, StateEffect, StateField } from '@codemirror/state';
import { Decoration, type DecorationSet, EditorView, keymap, lineNumbers } from '@codemirror/view';
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands';

const setErrorLine = StateEffect.define<number | null>();

const errorLine = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(deco, tr) {
    deco = deco.map(tr.changes);
    for (const effect of tr.effects) {
      if (!effect.is(setErrorLine)) continue;
      const line = effect.value;
      deco =
        line === null || line < 1 || line > tr.state.doc.lines
          ? Decoration.none
          : Decoration.set([Decoration.line({ class: 'cm-error-line' }).range(tr.state.doc.line(line).from)]);
    }
    return deco;
  },
  provide: (field) => EditorView.decorations.from(field),
});

type Props = {
  /** Changes when another key is shown; the editor then loads `text` (and its undo history starts over). */
  docKey: string;
  text: string;
  errorLine: number | null;
  onChange: (text: string) => void;
};

export function ScriptEditor({ docKey, text, errorLine: line, onChange }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const changed = useRef(onChange);
  changed.current = onChange;

  useEffect(() => {
    const v = new EditorView({ parent: host.current! });
    view.current = v;
    return () => v.destroy();
  }, []);

  useEffect(() => {
    view.current!.setState(
      EditorState.create({
        doc: text,
        extensions: [
          lineNumbers(),
          history(),
          keymap.of([...defaultKeymap, ...historyKeymap]),
          errorLine,
          EditorView.updateListener.of((u) => {
            if (u.docChanged) changed.current(u.state.doc.toString());
          }),
        ],
      }),
    );
    // Only a new key reloads the text; the core's echo of our own edits must not reset the cursor.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docKey]);

  useEffect(() => {
    view.current!.dispatch({ effects: setErrorLine.of(line) });
  }, [line, docKey]);

  return <div className="editor" ref={host} />;
}
