// F18 R7: a question's buttons say what they do; the core sends the labels.
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { Question } from './generated/core-protocol';
import { QuestionDialog } from './QuestionDialog';

const question = (fields: Partial<Question>): Question => ({
  type: 'question', id: 1, kind: 'askyesno_warning', title: 'Delete profiles?', message: 'Save will delete 3 profiles.',
  choices: [], devices: [], buttons: null, ...fields,
});

const shown = () => screen.getAllByRole('button').map((b) => [b.textContent, b.className]);

describe('QuestionDialog', () => {
  it('shows the labels of the core, No first and the action as a danger button', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer}
      question={question({ buttons: { yes: 'Delete 3 profiles', no: 'Cancel save', danger: true } })} />);
    expect(shown()).toEqual([['Cancel save', 'btn secondary'], ['Delete 3 profiles', 'btn danger']]);
    await userEvent.click(screen.getByRole('button', { name: 'Delete 3 profiles' }));
    expect(onAnswer).toHaveBeenCalledWith(true);
  });

  it('makes the action of a choice primary, and its other button answers false', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer} question={question({
      kind: 'askyesno', title: null, buttons: { yes: 'Use on Pro', no: 'Use on 2020', danger: false },
    })} />);
    expect(shown()).toEqual([['Use on Pro', 'btn primary'], ['Use on 2020', 'btn secondary']]);
    await userEvent.click(screen.getByRole('button', { name: 'Use on 2020' }));
    expect(onAnswer).toHaveBeenCalledWith(false);
  });

  it('names the one button of a message, which answers null', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer}
      question={question({ kind: 'showwarning', buttons: { yes: 'Continue saving', no: null, danger: false } })} />);
    await userEvent.click(screen.getByRole('button', { name: 'Continue saving' }));
    expect(onAnswer).toHaveBeenCalledWith(null);
  });

  it('keeps Yes and No, OK and Cancel, or OK when the core sends no labels', () => {
    const { unmount } = render(<QuestionDialog onAnswer={() => {}} question={question({ kind: 'askokcancel' })} />);
    expect(shown()).toEqual([['Cancel', 'btn secondary'], ['OK', 'btn primary']]);
    unmount();
    render(<QuestionDialog onAnswer={() => {}} question={question({})} />);
    expect(shown()).toEqual([['No', 'btn secondary'], ['Yes', 'btn primary']]);
  });
});
