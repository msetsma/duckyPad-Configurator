import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { KeyEditor, ProfileView } from './generated/core-protocol';
import { KeySettings, nameFit } from './KeySettings';
import { TEXT_PAUSE_MS as NAME_PAUSE_MS, TextSender } from './editor/textSender';
import { FakeCore } from './transport/fake';
import { cleanKeyLine } from './keyName';
import { FakeKeySettings } from './transport/fake-key-settings';
import { FakeProfileSettings } from './transport/fake-profile-settings';

const profile: ProfileView = {
  name: 'Music', bg_color: '#234567', kd_color: null, dim_unused: true, landscape: false,
  upper_halfstep: false, lower_halfstep: false,
  keys: [{
    slot: 4, number: 5, name: 'Play', name_line2: 'Now', label: 'Play\nNow', background: '#ff0000', foreground: 'black',
    color: '#ff0000', allow_abort: true, dont_repeat: false, has_press_script: true, has_release_script: false, problems: 0,
  }],
};
const editor: KeyEditor = { slot: 4, exists: true, name_text: 'Play\nNow', script: '', check: null };
const empty: KeyEditor = { slot: 7, exists: false, name_text: '', script: '', check: null };

function panel(props: Partial<Parameters<typeof KeySettings>[0]> = {}) {
  const send = vi.fn();
  const onText = vi.fn();
  const sendNow = vi.fn();
  const all = {
    profileIndex: 2, profile, editor, model: 'pro' as const, page: 0, limit: 'portrait' as const, disabled: false, send,
    onText, sendNow, ...props,
  };
  const view = render(<KeySettings {...all} />);
  return { ...all, view, rerender: (next: Partial<typeof all>) => view.rerender(<KeySettings {...all} {...next} />) };
}

describe('key settings panel', () => {
  it('shows the selected key and sends its option and colour edits', async () => {
    const user = userEvent.setup();
    const { send } = panel();
    expect(screen.getByRole('heading', { name: 'Key 5' })).toBeInTheDocument();
    expect(screen.getByText('Play / Now')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('Play');
    expect(screen.getByRole('textbox', { name: 'Key name line 2' })).toHaveValue('Now');
    expect(screen.getByRole('checkbox', { name: 'Custom key color' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Press any key to abort' })).toBeChecked();
    await user.click(screen.getByRole('checkbox', { name: 'Disable auto-repeat' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'set_dont_repeat', value: true });
    await user.click(screen.getByRole('checkbox', { name: 'Press any key to abort' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'set_allow_abort', value: false });
    await user.click(screen.getByRole('checkbox', { name: 'Custom key color' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'set_key_custom_color', enabled: false });
    await user.click(screen.getByRole('button', { name: 'Remove key' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'remove_key' });
  });

  it('opens the key colour picker on the key colour, titled with the key name', async () => {
    const user = userEvent.setup();
    const { send } = panel();
    await user.click(screen.getByRole('button', { name: 'Key color' }));
    const dialog = within(await screen.findByRole('dialog', { name: 'Key color for Play' }));
    const hex = dialog.getByRole('textbox', { name: 'Hex color' });
    expect(hex).toHaveValue('#ff0000');
    await user.clear(hex);
    await user.type(hex, '#00ff00');
    await user.click(dialog.getByRole('button', { name: 'Apply' }));
    expect(send).toHaveBeenCalledWith({ name: 'set_key_color', color: '#00ff00' });
  });

  it('starts the picker at the profile colour for a key without its own', async () => {
    const user = userEvent.setup();
    panel({ profile: { ...profile, keys: [{ ...profile.keys[0], color: null }] } });
    expect(screen.getByRole('checkbox', { name: 'Custom key color' })).not.toBeChecked();
    await user.click(screen.getByRole('button', { name: 'Key color' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByRole('textbox', { name: 'Hex color' })).toHaveValue('#234567');
  });

  it.each([
    ['portrait', '5 letters, 2 lines'],
    ['landscape', '4 letters, 2 lines'],
    ['dp20', '7 letters, 1 line'],
  ] as const)('shows the %s name limit hint', (limit, hint) => {
    panel({ limit });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveAccessibleDescription(expect.stringContaining(hint));
  });

  it('takes one line on a 2020 and sends the name on Enter', async () => {
    const user = userEvent.setup();
    const { onText, sendNow } = panel({ limit: 'dp20', editor: { ...editor, name_text: 'Play' } });
    const box = screen.getByRole('textbox', { name: 'Key name' });
    expect(box.tagName).toBe('INPUT');
    await user.clear(box);
    await user.type(box, 'Stop{Enter}');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Stop' });
    expect(sendNow).toHaveBeenCalledTimes(1);
  });

  it('turns the options off on an empty slot and lets a name make a key', async () => {
    const user = userEvent.setup();
    const { send, onText, sendNow } = panel({ editor: empty });
    expect(screen.getByText('Type a name to make a key here.')).toBeInTheDocument();
    for (const name of ['Custom key color', 'Press any key to abort', 'Disable auto-repeat'])
      expect(screen.getByRole('checkbox', { name })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Remove key' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Key color' })).toBeDisabled();
    await user.type(screen.getByRole('textbox', { name: 'Key name' }), 'New');
    await user.tab();
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 7, text: 'New' });
    expect(sendNow).toHaveBeenCalledTimes(1);
    expect(send).not.toHaveBeenCalled();
  });

  it('hands every change of the name to the text sender and keeps what was typed', async () => {
    const user = userEvent.setup();
    const { onText } = panel();
    const box = screen.getByRole('textbox', { name: 'Key name' });
    const line2 = screen.getByRole('textbox', { name: 'Key name line 2' });
    await user.clear(box);
    await user.type(box, 'Hi{Enter}');
    expect(line2).toHaveFocus(); // Enter moves to line 2 on a Pro
    await user.clear(line2);
    await user.type(line2, 'there');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Hi\nthere' });
    expect(box).toHaveValue('Hi');
    expect(line2).toHaveValue('there');
    await user.clear(line2);
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Hi' });
  });

  it('counts the letters of each line against the hint', async () => {
    const user = userEvent.setup();
    panel();
    const box = screen.getByRole('textbox', { name: 'Key name' });
    expect(box).toHaveAccessibleDescription(expect.stringContaining('4/5'));
    await user.type(box, 'ing');
    expect(box).toHaveAccessibleDescription('5 letters, 2 lines 7/5 May not fit on the OLED');
  });

  it('gives a knob action one line, its knob sensitivity and no color, and keeps its line 2', async () => {
    const user = userEvent.setup();
    const knob: ProfileView = { ...profile, keys: [{ ...profile.keys[0], slot: 23, number: 24 }] };
    const { send, onText } = panel({ profile: knob, editor: { ...editor, slot: 23 } });
    expect(screen.getByRole('heading', { name: 'Lower knob, turn right' })).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Key color' })).toBeNull();
    await user.type(screen.getByRole('textbox', { name: 'Key name' }), 's');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 23, text: 'Plays\nNow' });
    await user.click(screen.getByRole('checkbox', { name: 'Increase lower encoder sensitivity' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'set_halfstep', upper: false, lower: true });
  });

  it('names an expansion channel by its module', () => {
    const channel: ProfileView = { ...profile, keys: [{ ...profile.keys[0], slot: 46, number: 47 }] };
    panel({ profile: channel, editor: { ...editor, slot: 46 }, page: 1 });
    expect(screen.getByRole('heading', { name: 'Module 2, CH3' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Key color' })).toBeEnabled();
  });

  it("keeps the typed text while it is on its way, then follows the core's", () => {
    const { rerender } = panel({ stale: true, editor: { ...editor, name_text: 'Play' } });
    const box = screen.getByRole('textbox', { name: 'Key name' });
    fireEvent.change(box, { target: { value: 'Typed' } });
    rerender({ stale: true, editor: { ...editor, name_text: 'Other' } });
    expect(box).toHaveValue('Typed');
    rerender({ stale: false, editor: { ...editor, name_text: 'Typed' } });
    expect(box).toHaveValue('Typed');
  });
});

describe('key names through the text sender', () => {
  const ok = { type: 'reply', id: 1, ok: true, error: null } as const;
  const refused = { type: 'reply', id: 1, ok: false, error: { code: 'refused', message: 'close_request is running' } } as const;

  it('sends the name once after a pause, quiet about a refusal, and again after a refusal', async () => {
    vi.useFakeTimers();
    try {
      const command = vi.fn().mockResolvedValueOnce(refused).mockResolvedValue(ok);
      const text = new TextSender({ command });
      text.put({ name: 'rename_key', profile: 2, slot: 4, text: 'Ra' });
      text.put({ name: 'rename_key', profile: 2, slot: 4, text: 'Race' });
      await act(async () => vi.advanceTimersByTime(NAME_PAUSE_MS));
      expect(command).toHaveBeenCalledTimes(1);
      expect(command).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Race' }, ['refused']);
      await act(async () => vi.advanceTimersByTime(NAME_PAUSE_MS));
      expect(command).toHaveBeenCalledTimes(2);
      expect(command).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Race' }, ['refused']);
      expect(text.pending.idle()).toBe(true);
      text.dispose();
    } finally {
      vi.useRealTimers();
    }
  });

  it('gives a name typed during an operation to the flush, and never sends it after', async () => {
    vi.useFakeTimers();
    try {
      const command = vi.fn().mockResolvedValue(ok);
      const text = new TextSender({ command });
      text.busy = true;
      text.put({ name: 'rename_key', profile: 2, slot: 4, text: 'Late' });
      await act(async () => vi.advanceTimersByTime(NAME_PAUSE_MS * 2));
      expect(command).not.toHaveBeenCalled();
      expect(text.pending.forFlush()).toEqual([{ name: 'rename_key', profile: 2, slot: 4, text: 'Late' }]);
      text.busy = false;
      await text.run([]);
      expect(command).not.toHaveBeenCalled();
      text.dispose();
    } finally {
      vi.useRealTimers();
    }
  });

  it("follows the core's name while the box holds no edit", () => {
    const { rerender } = panel();
    rerender({ editor: { ...editor, name_text: '' } });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('');
  });
});

describe('name fit', () => {
  it('warns past the hint and shows what the core stores', () => {
    expect(nameFit('Play\nNow', 'portrait', true)).toBe('');
    expect(nameFit('Pause', 'landscape', true)).toBe('May not fit on the OLED');
    expect(nameFit('Volume Up\nx', 'portrait', true)).toBe('May not fit on the OLED. Saved as "Volume / x"');
    expect(nameFit('Long name', 'dp20', true)).toBe('Saved as "Long na"');
    expect(nameFit(' \nx', 'portrait', true)).toBe('Line 1 is empty, so the name stays. Use Remove key to empty the slot.');
    expect(nameFit('', 'portrait', false)).toBe('');
  });

  it('describes the name box with the hint, its counter and the fit', () => {
    panel({ editor: { ...editor, name_text: 'Volume' } });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveAccessibleDescription('5 letters, 2 lines 6/5 May not fit on the OLED');
  });
});

describe('fake key settings', () => {
  it('cleans names as the core does and keeps a 2020 key its line 2', () => {
    const fake = new FakeKeySettings(new FakeProfileSettings());
    expect(cleanKeyLine('  a\tb  c  long name')).toBe('ab c l');
    const pro = fake.rename(profile, { name: 'rename_key', profile: 0, slot: 4, text: 'Pause\nx' }, 'pro');
    expect(pro.keys[0]).toMatchObject({ name: 'Pause', name_line2: 'x', label: 'Pause\nx' });
    const dp20 = fake.rename(profile, { name: 'rename_key', profile: 0, slot: 4, text: 'Stop\nignored' }, 'dp20');
    expect(dp20.keys[0]).toMatchObject({ name: 'Stop', name_line2: 'Now' });
    expect(fake.rename(profile, { name: 'rename_key', profile: 0, slot: 4, text: ' \nx' }, 'pro')).toBe(profile);
    const made = fake.rename(profile, { name: 'rename_key', profile: 0, slot: 0, text: 'New' }, 'pro');
    expect(made.keys.map((k) => k.slot)).toEqual([0, 4]);
    expect(made.keys[0]).toMatchObject({ number: 1, color: null, background: '#234567', foreground: 'white' });
  });

  it('shares the last picked colour with the profile settings', async () => {
    const settings = new FakeProfileSettings();
    const fake = new FakeKeySettings(settings);
    const plain = { ...profile, keys: [{ ...profile.keys[0], color: null }] };
    await settings.edit(plain, { name: 'set_profile_color', color: '#abcdef' }, vi.fn());
    expect(fake.edit(plain, 4, { name: 'set_key_custom_color', enabled: true }).keys[0].color).toBe('#abcdef');
    fake.edit(plain, 4, { name: 'set_key_color', color: '#010203' });
    expect((await settings.edit(plain, { name: 'set_keydown_color_enabled', enabled: true }, vi.fn())).kd_color).toBe('#010203');
    fake.select(profile, 4);
    expect(settings.lastColor).toBe('#ff0000');
    expect(fake.edit(profile, 4, { name: 'remove_key' }).keys).toEqual([]);
    expect(fake.edit(profile, 9, { name: 'set_allow_abort', value: true })).toBe(profile);
  });
});

describe('key settings in the app', () => {
  async function openKey(slot: number) {
    const core = new FakeCore();
    const user = userEvent.setup();
    render(<App transport={core} />);
    const open = await screen.findByRole('button', { name: 'Open folder' });
    await vi.waitFor(() => expect(open).toBeEnabled());
    await user.click(open);
    for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
      await screen.findByText(text);
      await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
    }
    await screen.findByRole('heading', { name: 'Shortcuts' });
    await vi.waitFor(() => expect(open).toBeEnabled());
    // The key grid's selection is slice 4.4; here the test clicks the slot for it.
    await act(() => core.send({ type: 'cmd', id: 9_000_001, command: { name: 'select_key', slot } }));
    await screen.findByRole('group', { name: 'Key settings' });
    return { core, user };
  }

  it('sends a held name before the next key command', async () => {
    const { core, user } = await openKey(0);
    const box = screen.getByRole('textbox', { name: 'Key name' });
    expect(box).toHaveValue('Copy');
    await user.clear(box);
    await user.type(box, 'Paste');
    await user.click(screen.getByRole('checkbox', { name: 'Press any key to abort' }));
    await vi.waitFor(() => {
      const names = core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
      const rename = names.findIndex((c) => c.name === 'rename_key');
      expect(names[rename]).toEqual({ name: 'rename_key', profile: 0, slot: 0, text: 'Paste' });
      expect(names.findIndex((c) => c.name === 'set_allow_abort')).toBeGreaterThan(rename);
    });
    await vi.waitFor(() => expect(within(screen.getByRole('list', { name: 'Keys' })).getByText('Paste')).toBeInTheDocument());
    expect(screen.getByRole('checkbox', { name: 'Press any key to abort' })).toBeChecked();
    expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
  });

  it('sends a held name before a command even when the box keeps the focus', async () => {
    const { core } = await openKey(0);
    const box = screen.getByRole('textbox', { name: 'Key name' });
    box.focus();
    fireEvent.change(box, { target: { value: 'Mute' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'Disable auto-repeat' }));
    expect(box).toHaveFocus();
    await vi.waitFor(() => {
      const commands = core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command.name] : []));
      expect(commands.slice(-2)).toEqual(['rename_key', 'set_dont_repeat']);
    });
    await vi.waitFor(() => expect(within(screen.getByRole('list', { name: 'Keys' })).getByText('Mute')).toBeInTheDocument());
    await new Promise((r) => setTimeout(r, NAME_PAUSE_MS * 2));
    expect(core.sent.filter((m) => m.type === 'cmd' && m.command.name === 'rename_key')).toHaveLength(1);
  });

  it('closes the panel when a profile setting clears the key selection, as the core does', async () => {
    const { user } = await openKey(0);
    await user.click(screen.getByRole('tab', { name: 'Profile' }));
    await user.click(screen.getByRole('checkbox', { name: 'Dim unused keys' }));
    await vi.waitFor(() => expect(screen.queryByRole('group', { name: 'Key settings', hidden: true })).toBeNull());
  });

  it('makes a key in an empty slot and removes it again', async () => {
    const { user } = await openKey(1);
    expect(screen.getByRole('button', { name: 'Remove key' })).toHaveAttribute('aria-disabled', 'true');
    const box = screen.getByRole('textbox', { name: 'Key name' });
    await user.type(box, 'Cut');
    const keys = within(screen.getByRole('list', { name: 'Keys' }));
    // The pause sends the name; the box keeps the focus while the key appears (KY-6).
    await vi.waitFor(() => expect(keys.getByText('Cut')).toBeInTheDocument(), { timeout: NAME_PAUSE_MS * 4 });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toBe(box);
    expect(box).toHaveFocus();
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Remove key' })).not.toHaveAttribute('aria-disabled'));
    await user.click(screen.getByRole('button', { name: 'Remove key' }));
    await vi.waitFor(() => expect(keys.queryByText('Cut')).toBeNull());
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('');
  });

  it('gives a held name to the flush of an operation', async () => {
    const { core, user } = await openKey(0);
    const box = screen.getByRole('textbox', { name: 'Key name' });
    await user.clear(box);
    await user.type(box, 'Held');
    act(() => void core.requestFlush());
    await vi.waitFor(() => expect(core.flushed).toEqual([{ name: 'rename_key', profile: 0, slot: 0, text: 'Held' }]));
  });
});
