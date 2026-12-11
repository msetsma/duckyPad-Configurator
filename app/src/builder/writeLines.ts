import { EditorView } from '@codemirror/view';

/**
 * The builder's lines into the script box as one edit, so Ctrl Z in the box takes them back. They go after the last
 * line, or replace the whole script (also when it holds only blank lines). The box then sends the text and the core
 * checks it, as for typed text.
 */
export function writeLines(view: EditorView, lines: string, replace: boolean): void {
  const doc = view.state.doc;
  const text = doc.toString();
  const whole = replace || text.trim() === '';
  const insert = whole || text.endsWith('\n') ? lines : `\n${lines}`;
  const from = whole ? 0 : doc.length;
  view.dispatch({
    changes: { from, to: doc.length, insert },
    selection: { anchor: from + insert.length },
    effects: EditorView.scrollIntoView(from + insert.length, { y: 'nearest' }),
    userEvent: 'input.builder',
  });
}
