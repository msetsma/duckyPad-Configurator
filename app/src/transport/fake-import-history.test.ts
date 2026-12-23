// The fake core keeps Import as an undo step of its own, as `core_process.history` does (dpc-1gy).
import { expect, test } from 'vitest';
import { PROTOCOL, type Command, type FlushEdit, type State } from '../generated/core-protocol';
import { FakeCore } from './fake';

async function opened(file: string) {
  const core = new FakeCore({ delay: 0 });
  let last: State | null = null;
  let pending: FlushEdit[] = [];
  let id = 0;
  let done: (() => void) | null = null;
  await core.onMessage((raw) => {
    const message = raw as { type: string; id: number; kind?: string };
    if (message.type === 'question')
      void core.send({ type: 'answer', id: message.id, value: message.kind === 'askopenfilename' ? file : true });
    if (message.type === 'flush') {
      void core.send({ type: 'flushed', id: message.id, edits: pending });
      pending = [];
    }
    if (message.type === 'state') last = message as unknown as State;
    if (message.type === 'reply' && message.id === id) done?.();
  });
  void core.send({ type: 'hello', protocol: PROTOCOL });
  const run = async (command: Command, edits: FlushEdit[] = []): Promise<State> => {
    pending = edits;
    id += 1;
    await new Promise<void>((resolve) => {
      done = resolve;
      void core.send({ type: 'cmd', id, command });
    });
    return last!;
  };
  await run({ name: 'open_folder', path: '/folder' });
  await run({ name: 'select_profile', index: 0 });
  await run({ name: 'select_key', slot: 0 });
  return run;
}

const typed = (text: string) => ({ name: 'store_script', profile: 0, slot: 0, tab: 'press', text }) as const;

test('undo after an edit and an import takes back the import only', async () => {
  const run = await opened('/zips/extra.zip');
  const names = (await run(typed('STRING one'))).profile_names;
  const imported = await run({ name: 'import_profile' }, [typed('STRING two')]);
  expect(imported.profile_names).toEqual([...names, 'Imported']);
  expect(imported.history).toEqual({ undo: 'import profile', redo: null });
  const undone = await run({ name: 'undo' });
  expect(undone.profile_names).toEqual(names);
  expect(undone.history).toEqual({ undo: 'edit script', redo: 'import profile' });
  expect(undone.key_editor?.script).toContain('STRING two'); // the text the import flushed stays
  expect((await run({ name: 'redo' })).profile_names).toEqual([...names, 'Imported']);
});

test('a cancelled import makes no step', async () => {
  const run = await opened('');
  expect((await run({ name: 'import_profile' })).history).toEqual({ undo: null, redo: null });
});
