import type { CoreView } from './core/client';
import { PROTOCOL } from './generated/core-protocol';

export type Tone = 'idle' | 'ok' | 'warn' | 'err';

export interface StatusLine {
  tone: Tone;
  title: string;
  sub: string;
}

const OPERATION_TEXT: Record<string, string> = {
  connect: 'Connecting...',
  save: 'Saving...',
  open_folder: 'Opening the folder...',
  import_profile: 'Importing...',
  export_profiles: 'Exporting...',
  close_request: 'Closing...',
};

const MODEL_TEXT = { pro: 'duckyPad Pro', dp20: 'duckyPad 2020', unknown: 'unknown model' } as const;

/** The status line under the pad (feature A6) for what the core last said. */
export function statusLine(view: CoreView): StatusLine {
  if (view.phase === 'stopped') return { tone: 'err', title: 'The core stopped', sub: view.stopped ?? '' };
  if (view.phase === 'refused')
    return {
      tone: 'err',
      title: 'Core version mismatch',
      sub: `The core speaks protocol ${view.hello?.protocol}, this app ${PROTOCOL}. Reinstall the app.`,
    };
  const state = view.state;
  if (view.phase === 'starting' || !state) return { tone: 'idle', title: 'Starting the core...', sub: '' };
  if (state.operation)
    return {
      tone: 'warn',
      title: OPERATION_TEXT[state.operation] ?? `${state.operation}...`,
      sub: view.progress || view.status || 'Input is locked until it ends.',
    };
  const model = MODEL_TEXT[state.device_model];
  switch (state.connection) {
    case 'local_dir':
      return { tone: 'ok', title: `Local folder (${model})`, sub: state.root_path };
    case 'usb_drive':
      return { tone: 'ok', title: `${model} drive`, sub: state.root_path };
    case 'hid':
      return { tone: 'ok', title: `${model} over USB`, sub: state.root_path };
    default:
      return { tone: 'idle', title: 'Not connected', sub: 'Press Connect, or open a profile folder.' };
  }
}
