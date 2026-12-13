// Whether Save shows what it will change before it writes (feature F21, owner decision 3). The core starts with
// it on; the user can turn it off here. The page stores the choice as it stores the backup count (`backupKeep.ts`),
// and the core holds it for Save (`set_save_preview`, `State.settings.save_preview`).
import { useEffect, useState } from 'react';
import type { CoreClient } from './core/client';
import type { State } from './generated/core-protocol';

const KEY = 'duckypad.savePreview';

function loadSavePreview(): boolean | null {
  try {
    const text = localStorage.getItem(KEY);
    return text === 'on' ? true : text === 'off' ? false : null;
  } catch {
    return null; // storage blocked: the core's choice (on)
  }
}

function storeSavePreview(on: boolean): void {
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    // Not stored; the core still keeps it until the app ends.
  }
}

export interface SavePreviewSetting {
  /** The core's choice, null before the first state. */
  value: boolean | null;
  /** An operation runs: the core refuses the change until it ends. */
  busy: boolean;
  choose: (on: boolean) => void;
}

/**
 * The Save preview setting. The core starts each run with it on, so whenever its choice differs from the stored one
 * and no operation runs, the page sends the stored choice again; an operation refuses it, and its end sends it once
 * more. With nothing stored the core's choice stands.
 */
export function useSavePreview(client: CoreClient, state: State | null): SavePreviewSetting {
  const [stored, setStored] = useState(loadSavePreview);
  const value = state?.settings.save_preview ?? null;
  const idle = !!state && !state.operation;

  useEffect(() => {
    if (stored === null || !idle || value === null || value === stored) return;
    void client.command({ name: 'set_save_preview', on: stored }, ['refused']);
  }, [client, stored, value, idle]);

  return {
    value,
    busy: !!state?.operation,
    choose: (on) => {
      storeSavePreview(on);
      setStored(on);
    },
  };
}
