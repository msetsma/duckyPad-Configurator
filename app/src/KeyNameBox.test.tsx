import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { ProfileView } from './generated/core-protocol';
import { KeyNameBox, nameFit, type NameBoxProps } from './KeyNameBox';
import { TEXT_PAUSE_MS as NAME_PAUSE_MS, TextSender } from './editor/textSender';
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

function box(props: Partial<NameBoxProps> = {}) {
  const onText = vi.fn();
  const sendNow = vi.fn();
  const all: NameBoxProps = {
    profileIndex: 2, slot: 4, text: 'Play\nNow', limit: 'portrait', lines: 2, exists: true, disabled: false, stale: false,
    hidden: false, onText, sendNow, ...props,
  };
  const view = render(<KeyNameBox {...all} />);
  return { onText, sendNow, rerender: (next: Partial<NameBoxProps>) => view.rerender(<KeyNameBox {...all} {...next} />) };
}

describe('key name box', () => {
  it('shows both lines of the name', () => {
    box();
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('Play');
    expect(screen.getByRole('textbox', { name: 'Key name line 2' })).toHaveValue('Now');
  });

  it.each([
    ['portrait', 2, '5 letters, 2 lines'],
    ['landscape', 2, '4 letters, 2 lines'],
    ['dp20', 1, '7 letters, 1 line'],
  ] as const)('shows the %s name limit hint', (limit, lines, hint) => {
    box({ limit, lines });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveAccessibleDescription(expect.stringContaining(hint));
  });

  it('takes one line on a 2020 and sends the name on Enter', async () => {
    const user = userEvent.setup();
    const { onText, sendNow } = box({ limit: 'dp20', lines: 1, text: 'Play' });
    const name = screen.getByRole('textbox', { name: 'Key name' });
    expect(name.tagName).toBe('INPUT');
    expect(screen.queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
    await user.clear(name);
    await user.type(name, 'Stop{Enter}');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Stop' });
    expect(sendNow).toHaveBeenCalledTimes(1);
  });

  it('lets a name make a key in an empty slot, sent when the box loses the focus', async () => {
    const user = userEvent.setup();
    const { onText, sendNow } = box({ slot: 7, text: '', exists: false });
    await user.type(screen.getByRole('textbox', { name: 'Key name' }), 'New');
    await user.click(document.body);
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 7, text: 'New' });
    expect(sendNow).toHaveBeenCalledTimes(1);
  });

  it('hands every change of the name to the text sender and keeps what was typed', async () => {
    const user = userEvent.setup();
    const { onText } = box();
    const name = screen.getByRole('textbox', { name: 'Key name' });
    const line2 = screen.getByRole('textbox', { name: 'Key name line 2' });
    await user.clear(name);
    await user.type(name, 'Hi{Enter}');
    expect(line2).toHaveFocus(); // Enter moves to line 2 on a Pro
    await user.clear(line2);
    await user.type(line2, 'there');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Hi\nthere' });
    expect(name).toHaveValue('Hi');
    expect(line2).toHaveValue('there');
    await user.clear(line2);
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 4, text: 'Hi' });
  });

  it('counts the letters of each line against the hint', async () => {
    const user = userEvent.setup();
    box();
    const name = screen.getByRole('textbox', { name: 'Key name' });
    expect(name).toHaveAccessibleDescription(expect.stringContaining('4/5'));
    await user.type(name, 'ing');
    expect(name).toHaveAccessibleDescription('5 letters, 2 lines 7/5 May not fit on the OLED');
  });

  it('gives a knob action one line and keeps its line 2', async () => {
    const user = userEvent.setup();
    const { onText } = box({ slot: 23, lines: 1 });
    expect(screen.queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
    await user.type(screen.getByRole('textbox', { name: 'Key name' }), 's');
    expect(onText).toHaveBeenLastCalledWith({ name: 'rename_key', profile: 2, slot: 23, text: 'Plays\nNow' });
  });

  it("keeps the typed text while it is on its way, then follows the core's", () => {
    const { rerender } = box({ stale: true, text: 'Play' });
    const name = screen.getByRole('textbox', { name: 'Key name' });
    fireEvent.change(name, { target: { value: 'Typed' } });
    rerender({ stale: true, text: 'Other' });
    expect(name).toHaveValue('Typed');
    rerender({ stale: false, text: 'Typed' });
    expect(name).toHaveValue('Typed');
  });

  it("follows the core's name while the box holds no edit", () => {
    const { rerender } = box();
    rerender({ text: '' });
    expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('');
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
    box({ text: 'Volume' });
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
