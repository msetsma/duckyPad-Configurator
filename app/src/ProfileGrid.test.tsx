import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { KeyView, ProfileView, State } from './generated/core-protocol';
import { ProfileGrid, type KeyGridCommand } from './ProfileGrid';
import { arrowTarget, EXPANSION_FIRST, switchOrder } from './keyGrid';

const PRO_SLOTS = [...Array(26).keys(), 36, 37, 38, 39, 40, 41, 42, 43];

function key(slot: number, name: string): KeyView {
  return {
    slot, number: slot + 1, name, name_line2: null, label: name, foreground: 'white', background: '#355486',
    color: null, allow_abort: false, dont_repeat: false, has_press_script: false, has_release_script: false, problems: 0,
  };
}

const PROFILE: ProfileView = {
  name: 'Work', bg_color: '#355486', kd_color: null, dim_unused: true, landscape: false,
  upper_halfstep: false, lower_halfstep: false, keys: [key(0, 'Copy'), key(1, 'Paste'), key(20, 'Vol+')],
};

const STATE = {
  type: 'state', version: 1, operation: null, unsaved: false, target_unknown: false, root_path: '/p', loads: 1, device_model: 'pro', connection: 'local_dir',
  profile_names: ['Work'], profile_summaries: [{ bg_color: '#355486', keys: 3, problems: 0 }], editable: true, max_profiles: 63, selected_profile: 0, profile: PROFILE, expansion_page: 0,
  visible_slots: PRO_SLOTS, key_name_limit: 'portrait', selected_key: null, tab: 'press', key_editor: null, history: { undo: null, redo: null }, clipboard: null, snippets: [],
  fw_update: { text: 'Firmware: Unknown', update_available: false },
  connect_hint: null,
  backups_dir: '',
  user_header: '', header_check: null, app_update: null, stdlib_fetch: null, settings: { backup_keep: 20, ui_scale: 1, save_preview: true, deploy_preview: true, library_root: '' },
    git: null, pad_copy: null, pad_connected: false, deploy_line: null, marks: { profiles: [], removed: 0, header: false, count: 0 }, pad_copies: [],
} satisfies State;

function setup(change: Partial<State> = {}, disabled = false) {
  const send = vi.fn<(command: KeyGridCommand) => void>();
  const state = { ...STATE, ...change };
  const view = render(<ProfileGrid state={state} profile={state.profile ?? PROFILE} disabled={disabled} send={send} />);
  return { send, ...view };
}

const slot = (name: RegExp | string) => screen.getByRole('button', { name });

/** The profile after the core swapped slots `a` and `b`. */
function swapped(a: number, b: number): ProfileView {
  const move = (n: number) => (n === a ? b : n === b ? a : n);
  return { ...PROFILE, keys: PROFILE.keys.map((item) => ({ ...item, slot: move(item.slot), number: move(item.slot) + 1 })) };
}

describe('select (G4, G5, G6, G17)', () => {
  it('a click on a key or an empty slot selects it', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    expect(screen.getByText(/^Select a key\./)).toBeInTheDocument();
    await user.click(slot('Key 1, Copy'));
    await user.click(slot('Key 3, empty'));
    expect(send.mock.calls).toEqual([[{ name: 'select_key', slot: 0 }], [{ name: 'select_key', slot: 2 }]]);
  });

  it('shows the selected key pressed', () => {
    setup({ selected_key: 1 });
    expect(slot('Key 2, Paste')).toHaveAttribute('aria-pressed', 'true');
    expect(slot('Key 1, Copy')).toHaveAttribute('aria-pressed', 'false');
    expect(screen.queryByText(/^Select a key\./)).toBeNull();
  });

  it('sends nothing while disabled or not editable', async () => {
    const user = userEvent.setup();
    for (const [change, disabled] of [[{}, true], [{ editable: false }, false]] as const) {
      const { send, unmount } = setup(change, disabled);
      await user.click(slot('Key 1, Copy'));
      expect(send).not.toHaveBeenCalled();
      unmount();
    }
  });
});

describe('keyboard (G16, G17, G18)', () => {
  it('arrow keys move the focus by screen position, Enter selects', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    slot('Key 1, Copy').focus();
    await user.keyboard('{ArrowRight}{ArrowDown}');
    expect(slot('Key 6, empty')).toHaveFocus();
    await user.keyboard('{ArrowUp}{ArrowUp}');
    expect(slot('Key 2, Paste')).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(send).toHaveBeenCalledWith({ name: 'select_key', slot: 1 });
  });

  it('each block is one Tab stop', async () => {
    const user = userEvent.setup();
    setup({ selected_key: 21 });
    const keys = within(screen.getByRole('list', { name: 'Keys' })).getAllByRole('button');
    expect(keys.filter((button) => button.tabIndex === 0)).toHaveLength(1);
    slot('Key 1, Copy').focus();
    await user.tab();
    // The knob card's sensitivity comes first, then its actions as one stop.
    expect(screen.getByRole('switch', { name: 'Increase upper encoder sensitivity' })).toHaveFocus();
    await user.tab();
    expect(slot(/^Encoder 1 turn left/)).toHaveFocus();
  });

  it('M carries a key and Enter drops it on another slot', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    slot('Key 1, Copy').focus();
    await user.keyboard('m');
    expect(screen.getByText(/^Moving Key 1/)).toBeInTheDocument();
    await user.keyboard('{ArrowDown}{Enter}');
    expect(send).toHaveBeenLastCalledWith({ name: 'move_key', source: 0, destination: 4 });
    expect(screen.queryByText(/^Moving/)).toBeNull();
  });

  it('Esc puts the carried key down; M on an empty slot carries nothing', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    slot('Key 1, Copy').focus();
    await user.keyboard('m{Escape}');
    expect(screen.queryByText(/^Moving/)).toBeNull();
    await user.keyboard('{ArrowRight}{ArrowRight}m');
    expect(screen.queryByText(/^Moving/)).toBeNull();
    expect(send).not.toHaveBeenCalled();
  });

  it('carries a key from the pad to an encoder', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    slot('Key 2, Paste').focus();
    await user.keyboard('m');
    await user.click(slot(/^Encoder 2 push/));
    expect(send).toHaveBeenCalledWith({ name: 'move_key', source: 1, destination: 25 });
  });

  it('a carried channel is dropped when its module page is no longer shown (B82)', async () => {
    const user = userEvent.setup();
    const profile = { ...PROFILE, keys: [...PROFILE.keys, key(36, 'Ch')] };
    const { send, rerender } = setup({ profile });
    slot(/^Module 1 CH1/).focus();
    await user.keyboard('m');
    expect(screen.getByText(/^Moving Module 1 CH1/)).toBeInTheDocument();
    const next = { ...STATE, profile, expansion_page: 1, visible_slots: [...PRO_SLOTS.slice(0, 26), 44, 45, 46, 47, 48, 49, 50, 51] };
    rerender(<ProfileGrid state={next} profile={profile} disabled={false} send={send} />);
    expect(screen.queryByText(/^Moving/)).toBeNull();
    // Back on module 1 the carry stays ended: a click selects.
    rerender(<ProfileGrid state={{ ...STATE, profile }} profile={profile} disabled={false} send={send} />);
    expect(screen.queryByText(/^Moving/)).toBeNull();
    await user.click(slot('Key 2, Paste'));
    expect(send).toHaveBeenLastCalledWith({ name: 'select_key', slot: 1 });
  });

  it('another profile in the same row ends the carry', async () => {
    const user = userEvent.setup();
    const { send, rerender } = setup();
    slot('Key 1, Copy').focus();
    await user.keyboard('m');
    const other = { ...PROFILE, name: 'Next' };
    rerender(<ProfileGrid state={{ ...STATE, profile: other }} profile={other} disabled={false} send={send} />);
    expect(screen.queryByText(/^Moving/)).toBeNull();
    await user.click(slot('Key 2, Paste'));
    expect(send).toHaveBeenLastCalledWith({ name: 'select_key', slot: 1 });
  });
});

describe('drag to swap (G8, G19)', () => {
  function drag(from: HTMLElement, to: HTMLElement | null) {
    fireEvent.pointerDown(from, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(to ?? document.body, { buttons: 1, clientX: 60, clientY: 60 });
  }

  it('drops a key on another slot, with feedback while dragging', () => {
    const { send, rerender } = setup();
    const source = slot('Key 1, Copy');
    const target = slot('Key 6, empty');
    drag(source, target);
    expect(source.closest('li')).toHaveClass('dragged');
    expect(target.closest('li')).toHaveClass('drop-target');
    expect(target).toHaveTextContent('move here');
    fireEvent.pointerUp(target, { clientX: 60, clientY: 60 });
    expect(send).toHaveBeenCalledWith({ name: 'move_key', source: 0, destination: 5 });
    expect(source.closest('li')).not.toHaveClass('dragged');
    const after = swapped(0, 5);
    const moved = { ...STATE, profile: after, selected_key: 5 } satisfies State;
    rerender(<ProfileGrid state={moved} profile={after} disabled={false} send={send} />);
  });

  it('an encoder or channel target shows "move"', () => {
    setup();
    const target = slot(/^Encoder 1 push/);
    drag(slot('Key 1, Copy'), target);
    expect(target.querySelector('.move-mark')).toHaveTextContent(/^move$/);
  });

  it('a drop off every slot selects the dragged key again', () => {
    const { send } = setup();
    drag(slot('Key 1, Copy'), null);
    fireEvent.pointerUp(document.body, { clientX: 60, clientY: 60 });
    expect(send.mock.calls).toEqual([[{ name: 'select_key', slot: 0 }]]);
  });

  it('a press on an empty slot starts no drag; a short move stays a click', () => {
    const { send } = setup();
    const empty = slot('Key 3, empty');
    drag(empty, slot('Key 1, Copy'));
    expect(empty.closest('li')).not.toHaveClass('dragged');
    fireEvent.pointerUp(document.body);
    expect(send).not.toHaveBeenCalled();
    const copy = slot('Key 1, Copy');
    fireEvent.pointerDown(copy, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(copy, { buttons: 1, clientX: 12, clientY: 11 });
    expect(copy.closest('li')).not.toHaveClass('dragged');
  });

  it('a press before the reply never drags the key that the reply puts under it (dpc-3ws)', () => {
    const { send, rerender } = setup({}, true);
    fireEvent.pointerDown(slot('Key 1, Copy'), { button: 0, clientX: 10, clientY: 10 });
    // The awaited swap lands: Paste is now where Copy was pressed.
    const after = swapped(0, 1);
    rerender(<ProfileGrid state={{ ...STATE, profile: after }} profile={after} disabled={false} send={send} />);
    const target = slot('Key 6, empty');
    fireEvent.pointerMove(target, { buttons: 1, clientX: 60, clientY: 60 });
    expect(slot('Key 1, Paste').closest('li')).not.toHaveClass('dragged');
    fireEvent.pointerUp(target, { clientX: 60, clientY: 60 });
    expect(send).not.toHaveBeenCalled();
  });

  it('a second touch on an empty slot leaves the running drag alone (dpc-3ws)', () => {
    const { send } = setup();
    const target = slot('Key 6, empty');
    drag(slot('Key 1, Copy'), target);
    fireEvent.pointerDown(slot('Key 3, empty'), { button: 0, clientX: 30, clientY: 30 });
    fireEvent.pointerUp(target, { clientX: 60, clientY: 60 });
    expect(send.mock.calls).toEqual([[{ name: 'move_key', source: 0, destination: 5 }]]);
  });

  it('a press before a command still drags when its moves come before the reply (dpc-3ws)', () => {
    const { send, rerender } = setup();
    const source = slot('Key 1, Copy');
    const target = slot('Key 6, empty');
    fireEvent.pointerDown(source, { button: 0, clientX: 10, clientY: 10 });
    rerender(<ProfileGrid state={STATE} profile={PROFILE} disabled send={send} />);
    fireEvent.pointerMove(target, { buttons: 1, clientX: 60, clientY: 60 });
    expect(source.closest('li')).toHaveClass('dragged');
    rerender(<ProfileGrid state={STATE} profile={PROFILE} disabled={false} send={send} />);
    fireEvent.pointerUp(target, { clientX: 60, clientY: 60 });
    expect(send.mock.calls).toEqual([[{ name: 'move_key', source: 0, destination: 5 }]]);
  });

  it('Escape cancels a drag, and the click of its release is not sent', async () => {
    const { send } = setup();
    const source = slot('Key 1, Copy');
    drag(source, slot('Key 2, Paste'));
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(source.closest('li')).not.toHaveClass('dragged');
    fireEvent.pointerUp(source);
    fireEvent.click(source);
    expect(send).not.toHaveBeenCalled();
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    fireEvent.click(source);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('a move with no button held ends the press without a drop', () => {
    const { send } = setup();
    const source = slot('Key 1, Copy');
    fireEvent.pointerDown(source, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(slot('Key 2, Paste'), { buttons: 0, clientX: 60, clientY: 60 });
    expect(source.closest('li')).not.toHaveClass('dragged');
    fireEvent.pointerUp(slot('Key 2, Paste'), { clientX: 60, clientY: 60 });
    expect(send).not.toHaveBeenCalled();
  });

  it('the click after a drop back on the own slot is not sent twice', async () => {
    const { send } = setup();
    const source = slot('Key 1, Copy');
    drag(source, source);
    fireEvent.pointerUp(source);
    fireEvent.click(source);
    expect(send.mock.calls).toEqual([[{ name: 'select_key', slot: 0 }]]);
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    fireEvent.click(source);
    expect(send).toHaveBeenCalledTimes(2);
  });

  it('a drag is dropped when the profile changes under it (B192)', () => {
    const { send, rerender } = setup();
    drag(slot('Key 1, Copy'), slot('Key 6, empty'));
    // PageDown or Ctrl+2 while the button is down: the grid now shows another profile.
    const other = { ...PROFILE, name: 'Games', keys: [key(0, 'Jump'), key(1, 'Run')] };
    rerender(<ProfileGrid state={{ ...STATE, selected_profile: 1, profile: other }} profile={other} disabled={false} send={send} />);
    const source = slot('Key 1, Jump');
    expect(source.closest('li')).not.toHaveClass('dragged');
    const target = slot('Key 4, empty');
    fireEvent.pointerUp(target, { clientX: 60, clientY: 60 });
    fireEvent.click(target);
    expect(send).not.toHaveBeenCalled();
  });

  it('a drag is dropped when the module page changes under it (B192)', () => {
    const { send, rerender } = setup();
    drag(slot('Key 1, Copy'), slot('Key 6, empty'));
    rerender(<ProfileGrid state={{ ...STATE, expansion_page: 1 }} profile={PROFILE} disabled={false} send={send} />);
    expect(slot('Key 1, Copy').closest('li')).not.toHaveClass('dragged');
    fireEvent.pointerUp(slot('Key 4, empty'), { clientX: 60, clientY: 60 });
    expect(send).not.toHaveBeenCalled();
  });
});

describe('layout (G9, G10, G11, G13)', () => {
  it('Rotate toggles the stored layout and the grid turns a quarter left', async () => {
    const user = userEvent.setup();
    const { send, rerender } = setup();
    await user.click(screen.getByRole('button', { name: /Rotate/ }));
    expect(send).toHaveBeenCalledWith({ name: 'set_landscape', value: true });
    const landscape = { ...PROFILE, landscape: true };
    rerender(<ProfileGrid state={{ ...STATE, profile: landscape }} profile={landscape} disabled={false} send={send} />);
    expect(screen.getByRole('button', { name: /Rotate/ })).toHaveAttribute('aria-pressed', 'true');
    const order = within(screen.getByRole('list', { name: 'Keys' })).getAllByRole('button').map((b) => b.getAttribute('aria-label'));
    expect(order.slice(0, 5)).toEqual(['Key 4, empty', 'Key 8, empty', 'Key 12, empty', 'Key 16, empty', 'Key 20, empty']);
  });

  it('a turned pad warns of key names longer than 4 letters; upright says nothing (owner issue 9)', () => {
    const turned = { ...PROFILE, landscape: true };
    const { rerender, send } = setup({ profile: turned, key_name_limit: 'landscape' });
    // Copy fits; Paste has 5 letters; Vol+ is an encoder, whose line the warning does not judge.
    expect(screen.getByText('1 name may be cut: 4 letters fit a line turned')).toBeInTheDocument();
    rerender(<ProfileGrid state={{ ...STATE, profile: PROFILE }} profile={PROFILE} disabled={false} send={send} />);
    expect(screen.queryByText(/Turned, the OLED/)).toBeNull();
  });

  it('the module strip hides and shows again; a hidden strip always offers to show it (owner issues 5, 23)', async () => {
    const user = userEvent.setup();
    const choose = vi.fn();
    const send = vi.fn();
    const withChannel = { ...PROFILE, keys: [...PROFILE.keys, key(EXPANSION_FIRST, 'Mute')] };
    const { rerender } = render(<ProfileGrid state={{ ...STATE, profile: withChannel }} profile={withChannel} disabled={false}
      send={send} modules={{ shown: true, choose }} />);
    await user.click(screen.getByRole('button', { name: 'Hide' }));
    expect(choose).toHaveBeenLastCalledWith(false);
    rerender(<ProfileGrid state={{ ...STATE, profile: withChannel }} profile={withChannel} disabled={false}
      send={send} modules={{ shown: false, choose }} />);
    expect(screen.queryByRole('list', { name: 'Expansion channels' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Show expansion modules (1 key)' }));
    expect(choose).toHaveBeenLastCalledWith(true);
    rerender(<ProfileGrid state={STATE} profile={PROFILE} disabled={false} send={send} modules={{ shown: false, choose }} />);
    expect(screen.getByRole('button', { name: 'Show expansion modules' })).toBeVisible();
  });

  it('encoders show a card per knob with its actions in words and its sensitivity; the module page turns', async () => {
    const user = userEvent.setup();
    const { send } = setup();
    for (const knob of ['Knob 1', 'Knob 2']) {
      const card = within(screen.getByRole('region', { name: knob }));
      expect(card.getAllByRole('listitem').map((li) => li.querySelector('.knob-dir')?.textContent)).toEqual(['Turn right', 'Turn left', 'Push']);
    }
    expect(within(screen.getByRole('list', { name: 'Knob 2 actions' })).getByText('Push')).toHaveAttribute('title', 'Lower knob: push it down');
    await user.click(screen.getByRole('switch', { name: 'Increase lower encoder sensitivity' }));
    expect(send).toHaveBeenLastCalledWith({ name: 'set_halfstep', upper: PROFILE.upper_halfstep, lower: !PROFILE.lower_halfstep });
    send.mockClear();
    expect(within(screen.getByRole('list', { name: 'Expansion channels' })).getAllByRole('listitem')).toHaveLength(8);
    await user.click(screen.getByRole('button', { name: 'Next module' }));
    await user.click(screen.getByRole('button', { name: 'Previous module' }));
    expect(send.mock.calls).toEqual([[{ name: 'turn_page', direction: 'next' }], [{ name: 'turn_page', direction: 'previous' }]]);
  });

  it('a nameless encoder key shows no second line (G10); module pages need an editable tree', () => {
    const profile = { ...PROFILE, keys: [{ ...key(20, ''), name: null, label: '', name_line2: 'Two' }] };
    setup({ profile, editable: false });
    expect(slot(/^Encoder 1 turn right/)).not.toHaveTextContent('Two');
    expect(screen.getByRole('button', { name: 'Next module' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('a 2020 shows 15 keys and no encoders or modules', () => {
    const visible = PRO_SLOTS.filter((n) => n < 20 && n % 4 !== 3);
    setup({ device_model: 'dp20', visible_slots: visible });
    expect(within(screen.getByRole('list', { name: 'Keys' })).getAllByRole('listitem')).toHaveLength(15);
    expect(screen.queryByRole('list', { name: 'Encoders' })).toBeNull();
    expect(screen.queryByRole('list', { name: 'Expansion channels' })).toBeNull();
  });
});

describe('keyGrid helpers', () => {
  it('landscape order turns the pad a quarter to the left', () => {
    const expected: number[] = [];
    for (let row = 0; row < 4; row++) for (let column = 0; column < 5; column++) expected.push(4 * column + (3 - row));
    expect(switchOrder([...Array(20).keys()], true)).toEqual(expected);
  });

  it('arrow targets stop at the edges', () => {
    expect(arrowTarget('ArrowLeft', 4, 20, 4)).toBeNull();
    expect(arrowTarget('ArrowRight', 3, 20, 4)).toBeNull();
    expect(arrowTarget('ArrowDown', 17, 20, 4)).toBeNull();
    expect(arrowTarget('ArrowDown', 5, 8, 4)).toBeNull();
    expect(arrowTarget('ArrowDown', 1, 8, 4)).toBe(5);
    expect(arrowTarget('x', 1, 8, 4)).toBeNull();
  });
});
