import { undo } from '@codemirror/commands';
import { EditorView } from '@codemirror/view';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import type { Command } from '../generated/core-protocol';
import { FakeCore } from '../transport/fake';

async function openFolder() {
  const fake = new FakeCore();
  // `hold` keeps the core's messages from the page until `release`, as a slow reply would.
  let holding = false;
  const held: (() => void)[] = [];
  const listen = fake.onMessage.bind(fake);
  vi.spyOn(fake, 'onMessage').mockImplementation((receive) => listen((message) => {
    if (holding) held.push(() => receive(message));
    else receive(message);
  }));
  const user = userEvent.setup();
  render(<App transport={fake} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(open).toBeEnabled());
  const hold = () => { holding = true; };
  const release = () => act(() => {
    holding = false;
    for (const deliver of held.splice(0)) deliver();
  });
  return { fake, user, hold, release };
}

/** Selects a key by sending the command the grid's click sends; its tab in the editor shows the script. */
async function selectKey(fake: FakeCore, slot: number) {
  await act(() => fake.send({ type: 'cmd', id: 1, command: { name: 'select_key', slot } }));
  return screen.findByRole('textbox', { name: 'On Press script' });
}

/** Opens the shown profile's settings from the path row's profile step. */
async function profileSettings(user: ReturnType<typeof userEvent.setup>, profile = 'Shortcuts') {
  await user.click(within(screen.getByRole('region', { name: 'Editor' })).getByRole('button', { name: 'Profile settings' }));
  return within(await screen.findByRole('dialog', { name: `${profile}: profile settings` }));
}

const viewOf = (box: HTMLElement) => EditorView.findFromDOM(box)!;
const textOf = (box: HTMLElement) => viewOf(box).state.doc.toString();

function type(box: HTMLElement, text: string) {
  const view = viewOf(box);
  act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text }, userEvent: 'input.type' }));
}

const commands = (fake: FakeCore): Command[] => fake.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
/** The shown script's check, in the Problems panel under the editor. */
const check = () => within(screen.getByRole('region', { name: 'Problems' })).getByRole('status');

describe('script editor', () => {
  it('shows the selected key On Press script and its check', async () => {
    const { fake } = await openFolder();
    expect(screen.queryByRole('region', { name: 'Script' })).toBeNull();
    const box = await selectKey(fake, 0);
    expect(textOf(box)).toBe('CONTROL c');
    await waitFor(() => expect(check()).toHaveTextContent('Valid'));
    expect(screen.getByRole('tab', { name: 'On Press' })).toHaveAttribute('aria-selected', 'true');
    expect(box.closest('.cm-editor')!.querySelector('.cm-lineNumbers')).not.toBeNull(); // owner 6.13
    expect(box.closest('.cm-editor')!.querySelector('.cm-lineWrapping')).toBeNull();
  });

  it('hides the script panel when a profile edit clears the key selection (P15, B67)', async () => {
    const { fake, user } = await openFolder();
    await selectKey(fake, 0);
    await user.click((await profileSettings(user)).getByRole('checkbox', { name: 'Dim unused keys' }));
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Script', hidden: true })).toBeNull());
    expect(screen.queryByRole('group', { name: 'Key', hidden: true })).toBeNull();
    await user.keyboard('{Escape}');
    await selectKey(fake, 0);
    await act(() => fake.send({ type: 'cmd', id: 2, command: { name: 'rename_profile', new_name: 'Renamed' } }));
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Script', hidden: true })).toBeNull());
    expect(screen.getByRole('heading', { name: 'Renamed' })).toBeInTheDocument();
  });

  it('shows an empty script box for an empty slot and makes a draft key when typed into (G5)', async () => {
    const { fake } = await openFolder();
    await selectKey(fake, 0);
    await act(() => fake.send({ type: 'cmd', id: 2, command: { name: 'select_key', slot: 1 } }));
    await screen.findByText(/^Empty slot: type a script to make key K2/);
    const box = screen.getByRole('textbox', { name: 'On Press script' });
    expect(textOf(box)).toBe('');
    type(box, 'STRING hi');
    await waitFor(
      () => expect(commands(fake)).toContainEqual({ name: 'store_script', profile: 0, slot: 1, tab: 'press', text: 'STRING hi' }),
      { timeout: 2000 },
    );
    expect(commands(fake)).toContainEqual({ name: 'rename_key', profile: 0, slot: 1, text: 'K2' });
    await waitFor(() => expect(screen.queryByText(/^Empty slot: type a script to make key K2/)).toBeNull());
  });

  it('sends the text after a pause, then the check, and marks the error line', async () => {
    const { fake } = await openFolder();
    const box = await selectKey(fake, 0);
    type(box, 'STRING hello\nBOGUS 1');
    await waitFor(() => expect(check()).toHaveTextContent('Unknown command: BOGUS'), { timeout: 2000 });
    const sent = commands(fake);
    expect(sent.slice(-2)).toEqual([
      { name: 'store_script', profile: 0, slot: 0, tab: 'press', text: 'STRING hello\nBOGUS 1' },
      { name: 'check_script' },
    ]);
    const lines = box.querySelectorAll('.cm-line');
    expect(lines[1]).toHaveClass('cm-error-line');
    expect(lines[0]).not.toHaveClass('cm-error-line');
    expect(check()).toHaveAttribute('data-error');
    await waitFor(() => expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument());
  });

  it('sends the pending text before another command (PR-22)', async () => {
    const { fake, user } = await openFolder();
    const box = await selectKey(fake, 0);
    type(box, 'STRING typed');
    await user.click(screen.getByRole('tab', { name: 'Media' }));
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Media' })).toHaveAttribute('aria-selected', 'true'));
    const sent = commands(fake);
    const store = sent.findIndex((c) => c.name === 'store_script');
    expect(sent[store]).toMatchObject({ text: 'STRING typed', profile: 0 });
    expect(sent[store + 1]).toEqual({ name: 'select_profile', index: 1 });
    // The pause timer finds nothing left to send.
    await new Promise((r) => setTimeout(r, 700));
    expect(commands(fake).filter((c) => c.name === 'store_script')).toHaveLength(1);
  });

  it("answers the core's flush request with the text not sent yet", async () => {
    const { fake } = await openFolder();
    const box = await selectKey(fake, 0);
    type(box, 'STRING before save');
    await act(async () => {
      await fake.requestFlush();
    });
    expect(fake.flushed).toEqual([{ name: 'store_script', profile: 0, slot: 0, tab: 'press', text: 'STRING before save' }]);
    await new Promise((r) => setTimeout(r, 700));
    expect(commands(fake).some((c) => c.name === 'store_script')).toBe(false);
  });

  it('switches tabs without a notice, marks a release script and keeps undo per tab', async () => {
    const { fake, user } = await openFolder();
    const press = await selectKey(fake, 0);
    type(press, 'STRING pressed');
    await user.click(screen.getByRole('tab', { name: 'On Release' }));
    const release = await screen.findByRole('textbox', { name: 'On Release script' });
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(textOf(release)).toBe('');
    // The press text went first, then the tab, then the check.
    const sent = commands(fake);
    const tab = sent.findIndex((c) => c.name === 'select_tab');
    expect(sent[tab - 1]).toMatchObject({ name: 'store_script', tab: 'press', text: 'STRING pressed' });
    expect(sent[tab + 1]).toEqual({ name: 'check_script' });

    type(release, 'STRING up');
    await screen.findByRole('tab', { name: 'On Release, has a script' }, { timeout: 2000 });

    await user.click(screen.getByRole('tab', { name: 'On Press' }));
    const again = await screen.findByRole('textbox', { name: 'On Press script' });
    expect(textOf(again)).toBe('STRING pressed');
    act(() => void undo(viewOf(again))); // a fresh history: nothing from the release tab to undo (KY-27)
    expect(textOf(again)).toBe('STRING pressed');

    await user.click(screen.getByRole('tab', { name: 'On Release, has a script' }));
    await screen.findByRole('textbox', { name: 'On Release script' });
    expect(screen.queryByRole('alertdialog')).toBeNull(); // shown once
  });

  it('shows the core text again after a command, which may have replaced the selected key', async () => {
    const { fake, user } = await openFolder();
    const box = await selectKey(fake, 0);
    await waitFor(() => expect(fake.emitted.at(-1)?.type).toBe('reply'));
    const state = fake.emitted.filter((m) => m.type === 'state').at(-1)!;
    // As a drag of another key onto the selected slot (4.4) would: same slot, new script.
    act(() => fake.publish({ key_editor: { ...state.key_editor!, script: 'STRING swapped' } }));
    // A profile edit that keeps the key selection (the knob card's sensitivity; Dim unused keys clears it, as in the core).
    await user.click(screen.getByRole('switch', { name: 'Increase upper encoder sensitivity' }));
    await waitFor(() => expect(textOf(screen.getByRole('textbox', { name: 'On Press script', hidden: true }))).toBe('STRING swapped'));
    expect(box).not.toBeInTheDocument();
  });

  it('opens the duckyScript guide (S13) and the stdlib docs from the header editor (H8)', async () => {
    const { fake, user } = await openFolder();
    await selectKey(fake, 0);
    await user.click(screen.getByRole('button', { name: 'duckyScript Instructions' }));
    await waitFor(() => expect(commands(fake)).toContainEqual({ name: 'open_link', link: 'duckyscript_docs' }));
    await user.click(screen.getByRole('button', { name: /^User header:/ }));
    await user.click(await within(screen.getByRole('group', { name: 'User header' })).findByRole('button', { name: 'StdLib Docs' }));
    await waitFor(() => expect(commands(fake)).toContainEqual({ name: 'open_link', link: 'stdlib_docs' }));
  });

  it('stays Unsaved after a profile setting is toggled back (fake core)', async () => {
    const { fake, user } = await openFolder();
    const box = await selectKey(fake, 0);
    type(box, 'STRING edited');
    await waitFor(() => expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument(), { timeout: 2000 });
    // Dim unused keys clears the key selection; the dialog belongs to the profile, so it stays open for the second toggle.
    const dialog = await profileSettings(user);
    for (let i = 0; i < 2; i++) {
      await user.click(dialog.getByRole('checkbox', { name: 'Dim unused keys' }));
      await waitFor(() => expect(fake.emitted.at(-1)?.type).toBe('reply'));
    }
    expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
  });

  it('keeps edited scripts across a profile rename and copies them on duplicate (fake core)', async () => {
    const { fake } = await openFolder();
    const box = await selectKey(fake, 0);
    type(box, 'STRING mine');
    await waitFor(() => expect(commands(fake)).toContainEqual(expect.objectContaining({ name: 'store_script', text: 'STRING mine' })), { timeout: 2000 });
    const send = (id: number, command: Command) => act(() => fake.send({ type: 'cmd', id, command }));
    await send(10, { name: 'rename_profile', new_name: 'Renamed' });
    expect(textOf(await selectKey(fake, 0))).toBe('STRING mine');
    await send(11, { name: 'duplicate_profile', new_name: 'Copy of it' });
    expect(textOf(await selectKey(fake, 0))).toBe('STRING mine');
  });

  it('keeps text typed while a command waits for its reply after the box remounts', async () => {
    const { fake, user, hold, release } = await openFolder();
    const box = await selectKey(fake, 0);
    // The toggle's reply is held back, so the text typed now is still held when the reply comes.
    hold();
    await user.click(screen.getByRole('switch', { name: 'Increase upper encoder sensitivity' }));
    type(box, 'STRING typed during the reply');
    release();
    await waitFor(() => expect(box).not.toBeInTheDocument());
    expect(textOf(screen.getByRole('textbox', { name: 'On Press script', hidden: true }))).toBe('STRING typed during the reply');
    await waitFor(() => expect(commands(fake)).toContainEqual(
      { name: 'store_script', profile: 0, slot: 0, tab: 'press', text: 'STRING typed during the reply' }), { timeout: 2000 });
  });

  it('is read-only while an operation runs', async () => {
    const { fake } = await openFolder();
    const box = await selectKey(fake, 0);
    expect(box).toHaveAttribute('contenteditable', 'true');
    act(() => fake.startOperation('save'));
    await waitFor(() => expect(box).toHaveAttribute('contenteditable', 'false'));
    expect(screen.getByRole('tab', { name: 'On Release' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('has a right-click menu: Cut, Copy and Delete need a selection; Select All, Undo (S10, S11)', async () => {
    const { fake, user } = await openFolder();
    const box = await selectKey(fake, 0);
    const item = (name: string) => screen.getByRole('menuitem', { name });
    fireEvent.contextMenu(box);
    await screen.findByRole('menu');
    for (const name of ['Cut', 'Copy', 'Delete', 'Undo', 'Redo']) expect(item(name)).toHaveAttribute('aria-disabled', 'true');
    await user.click(item('Select All'));
    expect(viewOf(box).state.selection.main.to).toBe('CONTROL c'.length);
    fireEvent.contextMenu(box);
    await screen.findByRole('menu');
    expect(item('Cut')).not.toHaveAttribute('aria-disabled', 'true');
    await user.click(item('Delete'));
    expect(textOf(box)).toBe('');
    fireEvent.contextMenu(box);
    await screen.findByRole('menu');
    await user.click(item('Undo'));
    expect(textOf(box)).toBe('CONTROL c');
  });

  it('Escape leaves the text box for the panel (D10)', async () => {
    const { fake, user } = await openFolder();
    const box = await selectKey(fake, 0);
    act(() => viewOf(box).focus());
    await user.keyboard('{Escape}');
    expect(screen.getByRole('region', { name: 'Script' })).toHaveFocus();
  });
});
