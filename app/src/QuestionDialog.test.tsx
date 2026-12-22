// F18 R7: a question's buttons say what they do; the core sends the labels.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { Question } from './generated/core-protocol';
import { QuestionDialog } from './QuestionDialog';

const question = (fields: Partial<Question>): Question => ({
  type: 'question', id: 1, kind: 'askyesno_warning', title: 'Delete profiles?', message: 'Save will delete 3 profiles.',
  choices: [], devices: [], buttons: null, preview: null, diff: null, ...fields,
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

  it('puts Cancel first and focused for askchoice so no choice is a scrambling default', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer} question={question({
      kind: 'askchoice', title: 'Confirm key layout after pull',
      message: 'Git pull changed profile files.', choices: ['Load as Pro layout', 'Load as 2020 layout'],
    })} />);
    expect(shown()).toEqual([
      ['Cancel', 'btn secondary'], ['Load as Pro layout', 'btn secondary'], ['Load as 2020 layout', 'btn secondary'],
    ]);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus());
    await userEvent.click(screen.getByRole('button', { name: 'Load as 2020 layout' }));
    expect(onAnswer).toHaveBeenCalledWith(1);
  });
});

describe('the Save preview (F21)', () => {
  const preview = (fields: Partial<NonNullable<Question['preview']>>, danger = false) => question({
    kind: 'save_preview', title: 'Save these changes?', message: 'Save makes the folder match the app.',
    buttons: { yes: 'Save', no: 'Cancel', danger },
    preview: { added: [], changed: [], removed: [], other: false, pad_changed: [], ...fields },
  });
  const list = (name: string) => screen.queryByRole('region', { name })?.querySelectorAll('li').length ?? null;

  it('lists the added, changed and removed profiles, Cancel first and focused, Save a danger button', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer}
      question={preview({ added: ['Work'], changed: ['Media', 'Zoom'], removed: ['Coding', 'Gaming'], other: true }, true)} />);
    expect(within(screen.getByRole('region', { name: 'Added profiles' })).getByText('Work')).toBeVisible();
    expect([list('Added profiles'), list('Changed profiles'), list('Removed profiles')]).toEqual([1, 2, 2]);
    expect(screen.getByRole('alertdialog')).toHaveTextContent('Files outside profile folders will change.');
    expect(shown()).toEqual([['Cancel', 'btn secondary'], ['Save', 'btn danger']]);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus());
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onAnswer).toHaveBeenCalledWith(false);
  });

  it('leaves out an empty list, makes Save primary when nothing is removed, and Save answers true', async () => {
    const onAnswer = vi.fn();
    render(<QuestionDialog onAnswer={onAnswer} question={preview({ changed: ['Media'] })} />);
    expect([list('Added profiles'), list('Changed profiles'), list('Removed profiles')]).toEqual([null, 1, null]);
    expect(screen.getByRole('alertdialog')).not.toHaveTextContent('Files outside profile folders');
    expect(shown()).toEqual([['Cancel', 'btn secondary'], ['Save', 'btn primary']]);
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(onAnswer).toHaveBeenCalledWith(true);
  });

  it('puts the removed profiles first, and a keyboard can reach and scroll the lists', async () => {
    render(<QuestionDialog onAnswer={() => {}}
      question={preview({ changed: Array.from({ length: 40 }, (_, i) => `P${i}`), removed: ['Gone'] }, true)} />);
    expect(screen.getAllByRole('region').map((region) => region.getAttribute('aria-label')))
      .toEqual(['Removed profiles', 'Changed profiles']);
    const lists = screen.getByRole('group', { name: 'What Save changes' });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus());
    await userEvent.tab();
    await userEvent.tab();
    expect(lists).toHaveFocus();
  });

  it('says so when no profile changes', () => {
    render(<QuestionDialog onAnswer={() => {}} question={preview({})} />);
    expect(screen.getByRole('alertdialog')).toHaveTextContent('No profile changes.');
  });
});
