import { describe, expect, it, vi } from 'vitest';
import type { Command, Reply, StoreScript } from '../generated/core-protocol';
import { PendingText } from './pendingText';
import { TextSender } from './textSender';

const script = (text: string, slot = 0): StoreScript => ({ name: 'store_script', profile: 0, slot, tab: 'press', text });
const ok = (id = 1): Reply => ({ type: 'reply', id, ok: true, error: null });
const refused: Reply = { type: 'reply', id: 1, ok: false, error: { code: 'refused', message: 'save is running' } };

describe('PendingText', () => {
  it('keeps one text per box, newest last, and takes them in that order', () => {
    const pending = new PendingText();
    pending.put(script('a'));
    pending.put({ name: 'store_header', text: 'h' });
    pending.put(script('ab'));
    expect(pending.take()).toEqual([{ name: 'store_header', text: 'h' }, script('ab')]);
    expect(pending.take()).toEqual([]);
  });

  it('gives a flush request the texts on their way and the pending ones', () => {
    const pending = new PendingText();
    pending.put(script('sent'));
    const [sent] = pending.take();
    pending.put(script('new', 1));
    expect(pending.forFlush()).toEqual([script('sent'), script('new', 1)]);
    expect(pending.idle()).toBe(false); // the sent one still waits for its reply
    pending.settle(sent, ok());
    expect(pending.idle()).toBe(true);
  });

  it('takes back a refused text, unless a flush took it or a newer one waits', () => {
    const pending = new PendingText();
    pending.put(script('first'));
    const [first] = pending.take();
    pending.settle(first, refused);
    expect(pending.take()).toEqual([script('first')]);

    pending.put(script('second'));
    const [second] = pending.take();
    pending.forFlush();
    pending.settle(second, refused);
    expect(pending.hasPending()).toBe(false);

    pending.put(script('third'));
    const [third] = pending.take();
    pending.put(script('fourth'));
    pending.settle(third, refused);
    expect(pending.take()).toEqual([script('fourth')]);
  });

  it('drops a text the core found stale (invalid)', () => {
    const pending = new PendingText();
    pending.put(script('stale'));
    const [stale] = pending.take();
    pending.settle(stale, { type: 'reply', id: 1, ok: false, error: { code: 'invalid', message: '' } });
    expect(pending.hasPending()).toBe(false);
  });
});

describe('TextSender', () => {
  function setup(reply: (command: Command) => Reply = () => ok()) {
    const sent: Command[] = [];
    const client = { command: vi.fn(async (command: Command) => { sent.push(command); return reply(command); }) };
    return { sent, text: new TextSender(client, 20) };
  }

  it('sends the text after a pause, then the check', async () => {
    const { sent, text } = setup();
    text.put(script('S'));
    text.put(script('ST'));
    expect(sent).toEqual([]);
    await vi.waitFor(() => expect(sent).toEqual([script('ST'), { name: 'check_script' }]));
  });

  it('sends a header text alone after a pause', async () => {
    const { sent, text } = setup();
    text.put({ name: 'store_header', text: 'REM' });
    await vi.waitFor(() => expect(sent).toEqual([{ name: 'store_header', text: 'REM' }]));
  });

  it('puts the pending text before a command, one command at a time', async () => {
    const { sent, text } = setup();
    text.put(script('typed'));
    const first = text.run([{ name: 'select_profile', index: 1 }]);
    const second = text.run([{ name: 'get_state' }]);
    await Promise.all([first, second]);
    expect(sent).toEqual([script('typed'), { name: 'select_profile', index: 1 }, { name: 'get_state' }]);
    await new Promise((r) => setTimeout(r, 40));
    expect(sent).toHaveLength(3);
  });

  it('holds the text during an operation, for the flush request', async () => {
    const { sent, text } = setup();
    text.busy = true;
    text.put(script('held'));
    await new Promise((r) => setTimeout(r, 40));
    expect(sent).toEqual([]);
    expect(text.pending.forFlush()).toEqual([script('held')]);
  });

  it('sends a refused text again after the next pause', async () => {
    let refuse = true;
    const { sent, text } = setup((command) => (command.name === 'store_script' && refuse ? ((refuse = false), refused) : ok()));
    text.put(script('again'));
    await vi.waitFor(() => expect(sent.filter((c) => c.name === 'store_script')).toHaveLength(2));
  });
});
