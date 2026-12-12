// Slice 4.10: the page's side of the close guard (checklist D2 to D5, D17). The shell sends
// `close_request` with a negative id (here `FakeCore.requestClose`); the core flushes the page's
// text, refuses during an operation and asks about unsaved changes.
import { EditorView } from '@codemirror/view';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { closeRefusedText } from './closeGuard';
import { FakeCore } from './transport/fake';

type User = ReturnType<typeof userEvent.setup>;

const badge = () => screen.queryByText('Unsaved', { exact: true });
const closeReply = (core: FakeCore, id: number) =>
  core.emitted.find((m) => m.type === 'reply' && m.id === id);

async function start(core = new FakeCore()) {
  const user = userEvent.setup();
  const view = render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  return { core, user, view };
}

async function openFolder(user: User) {
  await user.click(screen.getByRole('button', { name: 'Open folder' }));
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
}

function typeInto(box: HTMLElement, text: string) {
  const view = EditorView.findFromDOM(box)!;
  act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text }, userEvent: 'input.type' }));
}

describe('close guard', () => {
  it('words the refusal by the running operation, else by the core message (D2)', () => {
    expect(closeRefusedText('save', 'save is running')).toBe('Save is running. Wait for it to finish, then close the window.');
    expect(closeRefusedText('import_profile', 'x')).toBe('Import is running. Wait for it to finish, then close the window.');
    expect(closeRefusedText('fetch_x', 'fetch_x is running')).toBe('fetch_x is running. Wait for it to finish, then close the window.');
  });

  it('refuses a close during an operation, says what to wait for and drops the card when it ends (D2, D3)', async () => {
    const { core } = await start();
    act(() => core.startOperation('connect'));
    act(() => core.requestClose(-1));
    const card = await screen.findByRole('alert');
    expect(card).toHaveTextContent('Close refused');
    expect(card).toHaveTextContent('Connect is running. Wait for it to finish, then close the window.');
    expect(closeReply(core, -1)).toMatchObject({ ok: false, error: { code: 'refused' } });
    act(() => core.endOperation());
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    // Idle and nothing unsaved: the next close goes through.
    act(() => core.requestClose(-2));
    await waitFor(() => expect(closeReply(core, -2)).toMatchObject({ ok: true }));
  });

  it('keeps other error cards when the operation ends', async () => {
    const { core } = await start();
    act(() => core.startOperation('save'));
    act(() => core.error('internal', 'something broke'));
    act(() => core.requestClose(-1));
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2));
    act(() => core.endOperation());
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(1));
    expect(screen.getByRole('alert')).toHaveTextContent('something broke');
  });

  it('flushes the script text still held, then asks; No keeps the window and the edits, Yes closes (D4, D5)', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await act(() => core.send({ type: 'cmd', id: 1, command: { name: 'select_key', slot: 0 } }));
    await user.click(screen.getByRole('tab', { name: 'Script' }));
    const box = await screen.findByRole('textbox', { name: 'On Press script' });
    typeInto(box, 'STRING not sent yet');
    act(() => core.requestClose(-1)); // before the pause in typing sends the text
    const dialog = await screen.findByRole('alertdialog', { name: 'Unsaved changes' });
    expect(core.flushed).toContainEqual({ name: 'store_script', profile: 0, slot: 0, tab: 'press', text: 'STRING not sent yet' });
    expect(dialog).toHaveTextContent('Close without saving?');
    await waitFor(() => expect(within(dialog).getByRole('button', { name: 'No' })).toHaveFocus()); // B40: No by default
    await user.keyboard('{Enter}');
    await waitFor(() => expect(closeReply(core, -1)).toMatchObject({ ok: false, error: { code: 'cancelled' } }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(screen.queryByRole('alert')).toBeNull(); // a cancelled close is the user's own answer, no error
    expect(badge()).toBeInTheDocument();

    act(() => core.requestClose(-2));
    await user.click(within(await screen.findByRole('alertdialog', { name: 'Unsaved changes' })).getByRole('button', { name: 'Yes' }));
    await waitFor(() => expect(closeReply(core, -2)).toMatchObject({ ok: true }));
  });

  it('takes the open header editor text into the close flush, and the question works over it (D4)', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await user.click(screen.getByRole('button', { name: 'Edit headers' }));
    const editor = await screen.findByRole('dialog', { name: 'Edit Headers' });
    typeInto(within(editor).getByRole('textbox', { name: 'User header' }), 'REM typed');
    act(() => core.requestClose(-1));
    const dialog = await screen.findByRole('alertdialog', { name: 'Unsaved changes' });
    expect(core.flushed).toContainEqual({ name: 'store_header', text: 'REM typed' });
    await user.click(within(dialog).getByRole('button', { name: 'No' }));
    await waitFor(() => expect(closeReply(core, -1)).toMatchObject({ error: { code: 'cancelled' } }));
    expect(badge()).toBeInTheDocument();
  });

  it('keeps an open profile dialog and its typed name through the question (B210)', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await user.click(screen.getByRole('button', { name: 'Profile actions' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Rename' }));
    const name = within(await screen.findByRole('dialog', { name: 'Rename profile' })).getByRole('textbox');
    await user.clear(name);
    await user.type(name, 'Foo');
    act(() => core.publish({ unsaved: true }));
    act(() => core.requestClose(-1));
    await user.click(within(await screen.findByRole('alertdialog', { name: 'Unsaved changes' })).getByRole('button', { name: 'No' }));
    await waitFor(() => expect(closeReply(core, -1)).toMatchObject({ error: { code: 'cancelled' } }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(within(screen.getByRole('dialog', { name: 'Rename profile' })).getByRole('textbox')).toHaveValue('Foo');
  });

  it('answers nothing for a page that reloads: the core settles the question, the new page shows none (D17)', async () => {
    const { core, user, view } = await start();
    await openFolder(user);
    act(() => core.publish({ unsaved: true }));
    act(() => core.requestClose(-1));
    await screen.findByRole('alertdialog', { name: 'Unsaved changes' });
    view.unmount(); // the page reloads: the new page says hello, which answers the open question No
    render(<App transport={core} />);
    await waitFor(() => expect(closeReply(core, -1)).toMatchObject({ ok: false, error: { code: 'cancelled' } }));
    await screen.findByRole('heading', { name: 'Shortcuts' });
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(badge()).toBeInTheDocument();
  });
});
