// The fake core's pad copies (F8 S3): the open copy, Deploy, New and Rename pad copy and the library folder.
// A sketch of `pad_copies.PadCopies`: Connect opens the pad's copy (`connected`), Save writes the copy, and
// Deploy saves unsaved edits first and then puts the copy on the pad. No file and no device is reached.
import type { Command, PadCopyView, Question, State } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>) => Promise<unknown>;

/** The library folder the fake core starts with, as `~/.duckypad_config`. */
export const FAKE_LIBRARY = '/home/user/.duckypad_config';

export interface PadCopyHost {
  state(): State;
  ask: Ask;
  publish(change: Partial<State>): void;
  /** Save the model (the fake's Save); resolves once it ended. */
  save(): Promise<void>;
}

type PadCopyCommand = Extract<Command, { name: 'deploy' | 'open_pad_copy' | 'new_pad_copy' | 'rename_pad_copy' | 'set_library_root' }>;

/** The fields a Connect to a duckyPad sets: its copy opens, linked to it, and the pad has it. */
export function connected(model: 'pro' | 'dp20', serial: string): Partial<State> {
  const copyModel = model === 'pro' ? 'pro' : '2020';
  const copy: PadCopyView = {
    folder: `${copyModel}-${serial}`, pad_name: model === 'pro' ? 'duckyPad Pro' : 'duckyPad 2020',
    model: copyModel, serial, last_deploy: null,
  };
  return { pad_copy: copy, pad_connected: true, deploy_line: { state: 'on_pad', profiles: 0 } };
}

/** Run one pad copy command; resolves with an error code, or undefined when it ended well. */
export async function runPadCopyCommand(host: PadCopyHost, command: PadCopyCommand): Promise<'invalid' | undefined> {
  const state = host.state();
  switch (command.name) {
    case 'set_library_root': {
      const root = command.path ?? FAKE_LIBRARY;
      if (root !== state.settings.library_root) host.publish({ settings: { ...state.settings, library_root: root } });
      return;
    }
    case 'new_pad_copy': {
      const copy: PadCopyView = {
        folder: 'new-1', pad_name: command.pad_name ?? (command.model === 'pro' ? 'duckyPad Pro' : 'duckyPad 2020'),
        model: command.model, serial: null, last_deploy: null,
      };
      host.publish({ pad_copy: copy, pad_connected: false, deploy_line: { state: 'never_deployed', profiles: 0 } });
      return;
    }
    case 'rename_pad_copy':
      if (!state.pad_copy) return void await host.ask({ kind: 'showerror', title: 'Pad copy', message: 'Open a pad copy to rename it.' });
      host.publish({ pad_copy: { ...state.pad_copy, pad_name: command.pad_name } });
      return;
    case 'open_pad_copy':
      if (state.pad_copy?.folder === command.folder) return;
      return void await host.ask({ kind: 'showerror', title: 'Pad copy', message: `There is no pad copy '${command.folder}'.` });
    case 'deploy':
      return deploy(host);
  }
}

async function deploy(host: PadCopyHost): Promise<undefined> {
  const copy = host.state().pad_copy;
  if (!copy || !copy.serial) {
    await host.ask({ kind: 'showerror', title: 'Deploy', message: copy
      ? 'This copy is not linked to a duckyPad yet. Connect its duckyPad once to link it, then Deploy.'
      : 'Deploy writes a pad copy to its duckyPad. Open a pad copy, or Connect a duckyPad, first.' });
    return;
  }
  if (host.state().unsaved) await host.save();
  if (host.state().unsaved) return;
  if (!host.state().pad_connected) {
    await host.ask({ kind: 'showerror', title: 'Connect failed', message: `Connect ${copy.pad_name} to deploy.\n\nNothing was written.` });
    return;
  }
  host.publish({ deploy_line: { state: 'on_pad', profiles: 0 }, pad_copy: { ...copy, last_deploy: new Date().toISOString() } });
}
