// The user header in an editor tab (F24 B2, J16), with the logic of "Edit Headers" (slice 4.6, H1 to H9).
import { EditorView } from '@codemirror/view';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App } from '../App';
import { headerInUse } from '../editor/headerText';
import type { Command } from '../generated/core-protocol';
import { FakeCore } from '../transport/fake';
import { headerSummaryText, summarizeHeader } from './HeaderCard';

async function openFolder(fake = new FakeCore()) {
  const user = userEvent.setup();
  render(<App transport={fake} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  expect(card()).toBeNull(); // H1: no header until a load
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(open).toBeEnabled());
  return { fake, user };
}

const card = () => screen.queryByRole('button', { name: /^User header:/ });
const commands = (fake: FakeCore): Command[] => fake.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const check = () => within(screen.getByRole('region', { name: 'Problems' })).getByRole('status');
const editorTabs = () => within(screen.getByRole('tablist', { name: 'Editor tabs' }));

describe('the user header tab', () => {
  it('stores and checks the header as its tab turns live and after a pause, then re-checks the script once it is left', async () => {
    const { fake, user } = await openFolder();
    act(() => fake.publish({ user_header: 'REM shared\n' }));
    await waitFor(() => expect(card()).toHaveAccessibleName('User header: 0 functions, 0 defines')); // H2
    await user.click(card()!);
    expect(editorTabs().getByRole('tab', { name: /User header/ })).toHaveAttribute('aria-selected', 'true');
    expect(card()).toHaveAttribute('aria-pressed', 'true');
    const strip = screen.getByRole('group', { name: 'User header' });
    expect(strip).toHaveTextContent('To include this header, add "USE_UH" to your script.');
    expect(within(strip).getByRole('button', { name: 'Fetch latest standard library' })).toHaveAccessibleDescription(
      expect.stringContaining('To include, add "USE_STDLIB" to your script.'));
    const box = screen.getByRole('textbox', { name: 'User header' });
    await waitFor(() => expect(box).toHaveFocus()); // H12, J16
    await waitFor(() => expect(commands(fake).at(-1)).toEqual({ name: 'store_header', text: 'REM shared\n' }));
    await waitFor(() => expect(check()).toHaveTextContent('Code seems OK...'));

    const view = EditorView.findFromDOM(box)!;
    act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: 'REM ok\nBROKEN' } }));
    await waitFor(() => expect(check()).toHaveTextContent('Unknown command: BROKEN'), { timeout: 2000 });
    expect(box.querySelectorAll('.cm-line')[1]).toHaveClass('cm-error-line');
    await waitFor(() => expect(card()).toHaveAccessibleName(expect.stringContaining('has an error')));

    // H5: leaving the tab (a key picked on the pad) stores the text, then re-checks the shown script.
    act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: 'REM last' } }));
    await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
    await screen.findByRole('textbox', { name: 'On Press script' });
    await waitFor(() => {
      const sent = commands(fake);
      const store = sent.map((c) => c.name).lastIndexOf('store_header');
      expect(sent[store]).toEqual({ name: 'store_header', text: 'REM last' });
      expect(sent.slice(store + 1)).toContainEqual({ name: 'check_script', force: true });
    });
    expect(screen.queryByRole('textbox', { name: 'User header' })).toBeNull();
  });

  it('closes with its tab and re-checks the script (H5)', async () => {
    const { fake, user } = await openFolder();
    await user.click(card()!);
    const box = screen.getByRole('textbox', { name: 'User header' });
    await waitFor(() => expect(box).toHaveFocus());
    const view = EditorView.findFromDOM(box)!;
    act(() => view.dispatch({ changes: { from: 0, insert: 'USE_STDLIB' } }));
    await user.click(editorTabs().getByRole('button', { name: 'Close User header' }));
    await waitFor(() => expect(screen.queryByRole('textbox', { name: 'User header' })).toBeNull());
    await waitFor(() => expect(commands(fake).slice(-2)).toEqual([
      { name: 'store_header', text: 'USE_STDLIB' },
      { name: 'check_script', force: true },
    ]));
  });

  it('is read-only during an operation and hands the text to the flush request', async () => {
    const { fake, user } = await openFolder();
    await user.click(card()!);
    const box = screen.getByRole('textbox', { name: 'User header' });
    await waitFor(() => expect(commands(fake).at(-1)?.name).toBe('store_header'));
    const view = EditorView.findFromDOM(box)!;
    act(() => view.dispatch({ changes: { from: 0, insert: 'REM typed' } }));
    act(() => fake.startOperation('save'));
    await waitFor(() => expect(box).toHaveAttribute('contenteditable', 'false'));
    await act(async () => {
      await fake.requestFlush();
    });
    expect(fake.flushed).toEqual([{ name: 'store_header', text: 'REM typed' }]);
    expect(commands(fake).filter((c) => c.name === 'check_script')).toEqual([]);
    act(() => fake.endOperation());
    await waitFor(() => expect(box).toHaveAttribute('contenteditable', 'true'));
  });

  it('fetches the standard library from its strip', async () => {
    const { fake, user } = await openFolder();
    await user.click(card()!);
    await user.click(within(screen.getByRole('group', { name: 'User header' })).getByRole('button', { name: 'Fetch latest standard library' }));
    await waitFor(() => expect(commands(fake)).toContainEqual({ name: 'fetch_stdlib' }));
  });
});

describe('the header card', () => {
  it('counts the defines and functions, and an empty header', () => {
    expect(summarizeHeader('')).toEqual({ defines: 0, functions: 0, empty: true });
    expect(summarizeHeader(' \n\t\n')).toEqual({ defines: 0, functions: 0, empty: true });
    const header = 'DEFINE A 1\n  DEFINE B 2\nREM DEFINE C\nFUNCTION go()\nFUN short()\nEND_FUNCTION\nFUNCTION 9bad()';
    expect(summarizeHeader(header)).toEqual({ defines: 2, functions: 2, empty: false });
    expect(summarizeHeader('REM only')).toEqual({ defines: 0, functions: 0, empty: false });
  });

  it('writes the summary', () => {
    expect(headerSummaryText({ defines: 0, functions: 0, empty: true })).toBe('Empty: shared code for every key');
    expect(headerSummaryText({ defines: 1, functions: 1, empty: false })).toBe('1 function, 1 define');
    expect(headerSummaryText({ defines: 3, functions: 0, empty: false })).toBe('0 functions, 3 defines');
  });

  it('counts a header with only blank lines as not in use', () => {
    expect(headerInUse('')).toBe(false);
    expect(headerInUse(' \n\t\n')).toBe(false);
    expect(headerInUse('\nREM x')).toBe(true);
  });
});
