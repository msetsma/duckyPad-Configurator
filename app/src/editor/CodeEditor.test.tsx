import { EditorView } from '@codemirror/view';
import { act, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { CodeEditor } from './CodeEditor';

it('marks the line each new check names, also when the number is the same as before', () => {
  const props = { label: 'Box', initialText: 'A\nB\nC', readOnly: false, onChange: vi.fn() };
  const { rerender } = render(<CodeEditor {...props} check={{ ok: false, text: 'bad', line: 2 }} />);
  const box = screen.getByRole('textbox', { name: 'Box' });
  const marked = () => [...box.querySelectorAll('.cm-line')].findIndex((line) => line.classList.contains('cm-error-line')) + 1;
  expect(marked()).toBe(2);
  const view = EditorView.findFromDOM(box)!;
  act(() => view.dispatch({ changes: { from: 0, insert: 'NEW\n' } })); // the mark moves with its line
  expect(marked()).toBe(3);
  expect(props.onChange).toHaveBeenLastCalledWith('NEW\nA\nB\nC');
  rerender(<CodeEditor {...props} check={{ ok: false, text: 'bad', line: 2 }} />);
  expect(marked()).toBe(2);
  rerender(<CodeEditor {...props} check={{ ok: true, text: 'Code seems OK...', line: null }} />);
  expect(marked()).toBe(0);
});
