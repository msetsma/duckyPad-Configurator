// The fake core's contract: replay each recording of the real core (`contract/*.json`, written by
// tests/core_process/test_fake_contract.py) against the fake core, which must send the same questions
// and replies in the same order. A recording that no longer matches the fake means the fake drifted
// from the core: fix the fake, not the recording.
import { describe, expect, test } from 'vitest';
import { PROTOCOL, type ClientMessage, type Command, type State } from '../generated/core-protocol';
import { FakeCore } from './fake';

interface Recording {
  scenario: string;
  tree: string;
  /** Each reply comes after the editor fields of the last state before it (`_editor` in the Python test). */
  state: boolean;
  steps: { command: Record<string, unknown>; answers: unknown[] }[];
  messages: Record<string, unknown>[];
}

const RECORDINGS = Object.values(
  import.meta.glob<Recording>('./contract/*.json', { eager: true, import: 'default' }),
);
const FOLDER = '<folder>';

/** What a recording keeps of a core message (as `_kept` in the Python test), or null. */
function kept(message: Record<string, unknown>): Record<string, unknown> | null {
  if (message.type === 'question') {
    const { type, kind, title, message: text, buttons, preview } = message;
    return { type, kind, title, message: text, buttons, preview };
  }
  if (message.type === 'reply') {
    const error = message.error as { code?: string } | null | undefined;
    return { type: 'reply', ok: message.ok, error: error?.code ?? null };
  }
  return null;
}

/** The editor fields a recording with `state` keeps of the last state before a reply. */
function editor(state: State): Record<string, unknown> {
  const { unsaved, selected_profile, selected_key, key_undo, clipboard } = state;
  return { type: 'state', unsaved, selected_profile, selected_key, key_undo, clipboard: clipboard !== null,
    ...(state.snippets.length ? { snippets: state.snippets.map((item) => item.name) } : {}) };
}

async function replay(recording: Recording): Promise<Record<string, unknown>[]> {
  const core = new FakeCore({ delay: 0 });
  const got: Record<string, unknown>[] = [];
  let answers: unknown[] = [];
  let done: ((id: number) => void) | null = null;
  let last: State | null = null;
  const send = (msg: ClientMessage) => void core.send(msg);
  await core.onMessage((raw) => {
    const message = raw as Record<string, unknown> & { id: number };
    if (message.type === 'question') send({ type: 'answer', id: message.id, value: answers.shift() as never });
    if (message.type === 'flush') send({ type: 'flushed', id: message.id, edits: [] });
    if (message.type === 'state') last = message as unknown as State;
    if (message.type === 'reply' && recording.state && last) got.push(editor(last));
    const entry = kept(message);
    if (entry) got.push(entry);
    if (message.type === 'reply') done?.(message.id);
  });
  send({ type: 'hello', protocol: PROTOCOL });
  for (const [index, step] of recording.steps.entries()) {
    const id = index + 1;
    answers = [...step.answers];
    const command = Object.fromEntries(
      Object.entries(step.command).map(([key, value]) => [key, value === FOLDER ? `/contract/${recording.tree}` : value]),
    ) as unknown as Command;
    await new Promise<void>((resolve) => {
      done = (replied) => replied === id && resolve();
      send({ type: 'cmd', id, command });
    });
    expect(answers, `unasked answers left in step ${id}`).toEqual([]);
  }
  return got;
}

describe('the fake core replays the real core', () => {
  test('there are recordings', () => {
    expect(RECORDINGS.length).toBeGreaterThan(0);
  });

  test.each(RECORDINGS.map((recording) => [recording.scenario, recording] as const))('%s', async (_name, recording) => {
    expect(await replay(recording)).toEqual(recording.messages);
  });
});
