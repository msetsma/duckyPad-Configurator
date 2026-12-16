// F20: the command palette finds every command, profile and key by name.
import { act, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { showKey, usePalette } from './CommandPalette';
import type { Command, KeyView, State } from './generated/core-protocol';
import { nextKeyIndex } from './keyIndex';
import { FakeCore } from './transport/fake';

type User = ReturnType<typeof userEvent.setup>;

const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const selected = () => within(screen.getByRole('tablist', { name: 'Profiles' })).getByRole('tab', { selected: true });

async function start() {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  return { core, user };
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

async function openPalette(user: User) {
  await user.keyboard('{Control>}k{/Control}');
  const dialog = await screen.findByRole('dialog', { name: 'Command palette' });
  return { dialog, input: within(dialog).getByRole('combobox', { name: 'Find a command, profile or key' }) };
}

const option = (dialog: HTMLElement, name: string | RegExp) => within(dialog).getByRole('option', { name });

/** Each profile action as the palette and the profile menu name it. */
const PROFILE_ACTIONS: readonly [string, string][] = [
  ['New profile', 'New profile'], ['Duplicate profile', 'Duplicate'], ['Rename profile', 'Rename'],
  ['Profile settings', 'Settings...'],
  ['Move profile up', 'Move up'], ['Move profile down', 'Move down'], ['Move profile to position', 'Move to position...'],
  ['Remove profile', 'Remove'],
];

describe('the command palette', () => {
  it('opens on Ctrl+K as a combobox over a listbox, and Esc closes it, also with text typed', async () => {
    const { user } = await start();
    const { dialog, input } = await openPalette(user);
    expect(input).toHaveFocus();
    expect(input).toHaveAttribute('aria-controls', within(dialog).getByRole('listbox').id);
    await user.keyboard('sett');
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('runs a command with the keyboard, through the handler of its control', async () => {
    const { core, user } = await start();
    await openPalette(user);
    await user.keyboard('discord{Enter}');
    await waitFor(() => expect(core.opened).toEqual(['link:discord']));
    expect(screen.queryByRole('dialog', { name: 'Command palette' })).toBeNull();

    await openPalette(user);
    await user.keyboard('settings{Enter}');
    await screen.findByRole('main', { name: 'Settings' });
  });

  it('hides and shows the expansion module strip, as the Settings switch does (owner issue 5)', async () => {
    localStorage.removeItem('duckypad.moduleStrip');
    const { user } = await start();
    await openFolder(user);
    expect(screen.getByRole('list', { name: 'Expansion channels' })).toBeInTheDocument();
    await openPalette(user);
    await user.keyboard('hide expansion module strip{Enter}');
    await waitFor(() => expect(screen.queryByRole('list', { name: 'Expansion channels' })).toBeNull());
    expect(localStorage.getItem('duckypad.moduleStrip')).toBe('hidden');
    await openPalette(user);
    await user.keyboard('settings{Enter}');
    const settings = within(await screen.findByRole('main', { name: 'Settings' }));
    const toggle = settings.getByRole('checkbox', { name: 'Show expansion module strip' });
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    expect(localStorage.getItem('duckypad.moduleStrip')).toBeNull();
  });

  it('keeps a command off where its control is off', async () => {
    const { user } = await start();
    const { dialog } = await openPalette(user);
    for (const name of ['Save', 'Import profile...', 'Export profiles...'])
      expect(option(dialog, new RegExp(`^${name.replaceAll('.', '\\.')}`))).toHaveAttribute('aria-disabled', 'true');
    expect(option(dialog, /^Open folder/)).not.toHaveAttribute('aria-disabled', 'true');
    expect(within(dialog).getByText(/^Ctrl\+O$|^Cmd\+O$/)).toBeInTheDocument();
  });

  it('shows a profile by name', async () => {
    const { core, user } = await start();
    await openFolder(user);
    const { dialog } = await openPalette(user);
    expect(option(dialog, /^Shortcuts/)).toHaveTextContent('Shown');
    await user.keyboard('media{Enter}');
    await waitFor(() => expect(selected()).toHaveTextContent('Media'));
    expect(commands(core)).toContainEqual({ name: 'select_profile', index: 1 });
  });

  it('shows a key of another profile it has shown, and selects it', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await user.click(screen.getByRole('tab', { name: 'Media' }));
    await waitFor(() => expect(selected()).toHaveTextContent('Media'));
    await user.click(screen.getByRole('tab', { name: 'Shortcuts' }));
    await waitFor(() => expect(selected()).toHaveTextContent('Shortcuts'));

    const { dialog } = await openPalette(user);
    expect(option(dialog, /^Play/)).toHaveTextContent('Media · Key 1');
    const sentBefore = commands(core).length;
    await user.keyboard('play{Enter}');
    await waitFor(() => expect(selected()).toHaveTextContent('Media'));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Play' })).toHaveAttribute('aria-pressed', 'true'));
    expect(commands(core).slice(sentBefore)).toEqual([{ name: 'select_profile', index: 1 }, { name: 'select_key', slot: 0 }]);
  });

  it('runs a profile action through the dialog of its menu item', async () => {
    const { core, user } = await start();
    await openFolder(user);
    const { dialog } = await openPalette(user);
    for (const name of PROFILE_ACTIONS.map(([command]) => command)) expect(option(dialog, new RegExp(`^${name}`))).toBeInTheDocument();

    await user.keyboard('rename{Enter}');
    const rename = await screen.findByRole('dialog', { name: 'Rename profile' });
    expect(within(rename).getByRole('textbox')).toHaveValue('Shortcuts');
    await user.clear(within(rename).getByRole('textbox'));
    await user.keyboard('Work{Enter}');
    await waitFor(() => expect(selected()).toHaveTextContent('Work'));
    expect(commands(core)).toContainEqual({ name: 'rename_profile', new_name: 'Work' });
  });

  it('opens the shown profile\'s settings with no key selected (J17)', async () => {
    const { user } = await start();
    await openFolder(user);
    expect(screen.queryByRole('region', { name: 'Script' })).toBeNull();
    await openPalette(user);
    await user.keyboard('profile settings{Enter}');
    const settings = await screen.findByRole('dialog', { name: 'Shortcuts: profile settings' });
    expect(within(settings).getByRole('checkbox', { name: 'Dim unused keys' })).toBeInTheDocument();
  });

  it('keeps each profile action off exactly when its control in the profile menu is off', async () => {
    const { user } = await start();
    const before = (await openPalette(user)).dialog;
    for (const [command] of PROFILE_ACTIONS) expect(option(before, new RegExp(`^${command}`))).toHaveAttribute('aria-disabled', 'true');
    await user.keyboard('{Escape}');
    await openFolder(user);

    // The first profile cannot move up, the last cannot move down.
    for (const [profile, off] of [['Shortcuts', 'Move up'], ['Media', 'Move down']]) {
      await user.click(screen.getByRole('tab', { name: profile }));
      await waitFor(() => expect(selected()).toHaveTextContent(profile));
      const expected = PROFILE_ACTIONS.map(([, item]) => item === off);
      await user.click(screen.getByRole('button', { name: 'Profile actions' }));
      const menu = await screen.findByRole('menu');
      expect(PROFILE_ACTIONS.map(([, item]) => within(menu).getByRole('menuitem', { name: item }).getAttribute('aria-disabled') === 'true'))
        .toEqual(expected);
      await user.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('menu')).toBeNull());
      const { dialog } = await openPalette(user);
      expect(PROFILE_ACTIONS.map(([command]) => option(dialog, new RegExp(`^${command}`)).getAttribute('aria-disabled') === 'true'))
        .toEqual(expected);
      await user.keyboard('{Escape}');
    }
    expect(screen.getByRole('button', { name: 'New profile' })).toBeEnabled();
  });

  it('does not open while a question of the core is open', async () => {
    const { user } = await start();
    await user.click(screen.getByRole('button', { name: 'Open folder' }));
    await screen.findByText(/made from/);
    await user.keyboard('{Control>}k{/Control}');
    expect(screen.queryByRole('dialog', { name: 'Command palette' })).toBeNull();
  });
});

const key = (slot: number, name: string): KeyView => ({
  slot, number: null, name, name_line2: null, label: name, background: '', foreground: '', color: null,
  allow_abort: false, dont_repeat: false, has_press_script: false, has_release_script: false, problems: 0,
});

const STATE = {
  editable: true, operation: null, profile_names: ['A', 'B'], selected_profile: 0, expansion_page: 2,
  profile: { name: 'A', keys: [key(0, 'Copy')] },
} as unknown as State;

const ctrlK = () => act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, cancelable: true })); });

describe('usePalette', () => {
  it('opens on a Ctrl+K pressed while a reply is due once the reply comes', () => {
    const hook = renderHook(({ enabled, ready }) => usePalette(enabled, ready), { initialProps: { enabled: true, ready: false } });
    ctrlK();
    expect(hook.result.current[0]).toBe(false);
    hook.rerender({ enabled: true, ready: true });
    expect(hook.result.current[0]).toBe(true);
  });

  it('drops a waiting Ctrl+K when the page turns it off (a core question)', () => {
    const hook = renderHook(({ enabled, ready }) => usePalette(enabled, ready), { initialProps: { enabled: true, ready: false } });
    ctrlK();
    hook.rerender({ enabled: false, ready: false });
    hook.rerender({ enabled: true, ready: true });
    expect(hook.result.current[0]).toBe(false);
  });
});

describe('showKey', () => {
  it('turns to the channel page from the shown page, or from module 1 after a profile pick', () => {
    expect(showKey(STATE, 'A', 0)).toEqual([{ name: 'select_key', slot: 0 }]);
    expect(showKey(STATE, 'A', 36)).toEqual([
      { name: 'turn_page', direction: 'previous' }, { name: 'turn_page', direction: 'previous' }, { name: 'select_key', slot: 36 }]);
    expect(showKey(STATE, 'B', 44)).toEqual([
      { name: 'select_profile', index: 1 }, { name: 'turn_page', direction: 'next' }, { name: 'select_key', slot: 44 }]);
  });
});

describe('nextKeyIndex', () => {
  it('keeps the keys of each shown profile until it leaves the list or a load starts', () => {
    const seen = nextKeyIndex(nextKeyIndex(new Map(), STATE), { ...STATE, selected_profile: 1, profile: { name: 'B', keys: [key(1, 'Play')] } } as unknown as State);
    expect([...seen.keys()]).toEqual(['A', 'B']);
    expect([...nextKeyIndex(seen, { ...STATE, profile_names: ['B'], profile: null } as State).keys()]).toEqual(['B']);
    expect(nextKeyIndex(seen, { ...STATE, operation: 'open_folder' } as State).size).toBe(0);
  });
});
