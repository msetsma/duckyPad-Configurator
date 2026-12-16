// F22c: Copy key and Paste key in the key strip's menu, the palette and with Ctrl+C / Ctrl+V, over the fake core.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from './App';
import { mayReplaceScript } from './editor/ScriptEditor';
import type { Command, State } from './generated/core-protocol';
import { shortcutCommand, type ShortcutKey } from './shortcuts';
import { FakeCore } from './transport/fake';

const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const clipCommands = (core: FakeCore) => commands(core).filter((c) => c.name === 'copy_key' || c.name === 'paste_key');

const BASE = { key: '', code: '', ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, target: null };
const key = (change: Partial<ShortcutKey>): ShortcutKey => ({ ...BASE, ...change });
const KEY = { slot: 0, name: 'Copy', name_line2: null };
const SELECTED = {
  editable: true, profile_names: ['A'], selected_profile: 0, visible_slots: [0, 1], selected_key: 0,
  profile: { keys: [KEY] }, clipboard: { name: 'Copy', name_line2: null, color: null },
} as unknown as State;

afterEach(() => {
  document.body.replaceChildren();
  window.getSelection()?.removeAllRanges();
});

describe('Ctrl+C and Ctrl+V', () => {
  it('copy the selected key and paste into the selected slot, with Cmd as well', () => {
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true }), SELECTED)).toEqual({ name: 'copy_key', slot: 0 });
    expect(shortcutCommand(key({ key: 'C', metaKey: true }), SELECTED)).toEqual({ name: 'copy_key', slot: 0 });
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true }), { ...SELECTED, selected_key: 1 })).toEqual({ name: 'paste_key', slot: 1 });
    expect(shortcutCommand(key({ key: 'v', metaKey: true }), SELECTED)).toEqual({ name: 'paste_key', slot: 0 });
  });

  it('do nothing without a key to copy, a copied key, a selected slot or a loaded profile', () => {
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true }), { ...SELECTED, selected_key: 1 })).toBeNull();
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true }), { ...SELECTED, clipboard: null })).toBeNull();
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true }), { ...SELECTED, selected_key: null })).toBeNull();
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true }), { ...SELECTED, editable: false })).toBeNull();
    expect(shortcutCommand(key({ key: 'c' }), SELECTED)).toBeNull();
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true, shiftKey: true }), SELECTED)).toBeNull();
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true, altKey: true }), SELECTED)).toBeNull();
  });

  it('leave a text box, the script editor, a menu and a dialog their own copy and paste', () => {
    const box = document.createElement('input');
    const editor = document.createElement('div');
    editor.className = 'cm-content';
    editor.setAttribute('contenteditable', 'true'); // as CodeMirror's content element
    const line = document.createElement('div');
    editor.append(line);
    const menu = document.createElement('div');
    menu.setAttribute('role', 'menu');
    document.body.append(box, editor, menu);
    for (const target of [box, line, menu]) {
      expect(shortcutCommand(key({ key: 'c', ctrlKey: true, target }), SELECTED)).toBeNull();
      expect(shortcutCommand(key({ key: 'v', ctrlKey: true, target }), SELECTED)).toBeNull();
    }
    const dialog = document.createElement('div');
    dialog.setAttribute('role', 'dialog');
    document.body.append(dialog);
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true }), SELECTED)).toBeNull();
  });

  it('leave text selected on the page its own copy, unless a key or another control has the focus', () => {
    const text = document.createElement('p');
    text.textContent = 'Select me';
    const slot = document.createElement('button');
    document.body.append(text, slot);
    window.getSelection()!.selectAllChildren(text);
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true, target: document.body }), SELECTED)).toBeNull();
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true, target: document.body }), SELECTED)).toBeNull();
    // A click on a key leaves an older selection in Chromium: the focused key wins.
    expect(shortcutCommand(key({ key: 'c', ctrlKey: true, target: slot }), SELECTED)).toEqual({ name: 'copy_key', slot: 0 });
    expect(shortcutCommand(key({ key: 'v', ctrlKey: true, target: slot }), SELECTED)).toEqual({ name: 'paste_key', slot: 0 });
  });
});

async function openFolder() {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  await user.click(await screen.findByRole('button', { name: 'Open as Pro' }));
  await user.click(await screen.findByRole('button', { name: 'Use on Pro' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
  return { core, user };
}

type User = ReturnType<typeof userEvent.setup>;

/** Opens the key strip's menu and finds `name` in it; `closeMenu` closes it again. */
async function keyMenuItem(user: User, name: string) {
  await user.click(screen.getByRole('button', { name: 'Key menu' }));
  return screen.findByRole('menuitem', { name });
}

async function closeMenu(user: User) {
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
}

/** Waits for the key strip to show the picked slot: a name for a key, an empty box for an empty slot. */
const shows = (name: string) => waitFor(() => expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue(name));

describe('the script box', () => {
  it('keeps its text and undo history over a copy, and shows the core\'s text after a paste', () => {
    expect(mayReplaceScript([{ name: 'copy_key', slot: 0 }])).toBe(false);
    expect(mayReplaceScript([{ name: 'paste_key', slot: 0 }])).toBe(true);
  });
});

describe('Copy key and Paste key in the page', () => {
  it('copy a key, paste it into an empty slot of another profile, and undo the paste', async () => {
    const { core, user } = await openFolder();
    await user.click(screen.getByRole('button', { name: 'Key 3, empty' }));
    await shows('');
    expect(await keyMenuItem(user, 'Copy key')).toHaveAttribute('aria-disabled', 'true');
    const off = screen.getByRole('menuitem', { name: 'Paste key' });
    expect(off).toHaveAttribute('aria-disabled', 'true');
    expect(off).toHaveAttribute('title', 'Copy a key first');
    await closeMenu(user);

    await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
    await shows('Copy');
    await user.click(await keyMenuItem(user, 'Copy key'));
    await waitFor(() => expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }]));
    const paste = await keyMenuItem(user, 'Paste key');
    expect(paste).not.toHaveAttribute('aria-disabled');
    expect(paste).toHaveAttribute('title', 'Replace Copy with Copy (Undo paste brings it back)');
    await closeMenu(user);

    await user.click(screen.getByRole('tab', { name: 'Media' }));
    await user.click(await screen.findByRole('button', { name: 'Key 3, empty' }));
    await shows('');
    const here = await keyMenuItem(user, 'Paste key');
    expect(here).toHaveAttribute('title', 'Paste Copy here');
    await user.click(here);
    const pasted = await screen.findByRole('button', { name: 'Key 3, Copy' });
    expect(pasted).toHaveAttribute('aria-pressed', 'true');
    expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }, { name: 'paste_key', slot: 2 }]);

    await user.click(screen.getByRole('button', { name: 'Undo paste' }));
    await screen.findByRole('button', { name: 'Key 3, empty' });
  });

  it('copy and paste with Ctrl+C and Ctrl+V on the grid, not in the name box', async () => {
    const { core, user } = await openFolder();
    await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
    await shows('Copy');
    // A click on a key puts the cursor in its script (J1): the key takes the focus back for the shortcut.
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'On Press script' })).toHaveFocus());
    screen.getByRole('button', { name: 'Key 1, Copy' }).focus();
    await user.keyboard('{Control>}c{/Control}');
    await waitFor(() => expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }]));
    await user.click(screen.getByRole('button', { name: 'Key 2, empty' }));
    await shows('');
    const name = screen.getByRole('textbox', { name: 'Key name' });
    fireEvent.keyDown(name, { key: 'v', ctrlKey: true });
    await new Promise((r) => setTimeout(r, 20));
    expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }]);

    screen.getByRole('button', { name: 'Key 2, empty' }).focus();
    await user.keyboard('{Control>}v{/Control}');
    await screen.findByRole('button', { name: 'Key 2, Copy' });
    await user.keyboard('{Control>}z{/Control}');
    await screen.findByRole('button', { name: 'Key 2, empty' });
    expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }, { name: 'paste_key', slot: 1 }]);
  });

  it('lists Copy key and Paste key in the command palette, Paste off until a key is copied', async () => {
    const { core, user } = await openFolder();
    await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
    await shows('Copy');
    await user.keyboard('{Control>}k{/Control}');
    const palette = await screen.findByRole('dialog', { name: 'Command palette' });
    await user.keyboard('key');
    expect(within(palette).getByRole('option', { name: /^Paste key/ })).toHaveAttribute('aria-disabled', 'true');
    await user.click(within(palette).getByRole('option', { name: /^Copy key/ }));
    await waitFor(() => expect(clipCommands(core)).toEqual([{ name: 'copy_key', slot: 0 }]));
    expect(await keyMenuItem(user, 'Paste key')).not.toHaveAttribute('aria-disabled');
  });
});
