// Whether Save shows what it will change before it writes (feature F21, owner decision 3), and whether Deploy does
// (F8 S4, "Show Deploy preview"). The core starts with each on; the user can turn them off in Settings. The page
// stores each choice as it stores the backup count (`backupKeep.ts`), and the core holds it (`set_save_preview`,
// `State.settings.save_preview`; `set_deploy_preview`, `State.settings.deploy_preview`). A Save into a pad copy has
// no preview; Deploy shows its preview also with the setting off when the pad changed since the last Deploy.
import { useEffect, useState } from 'react';
import type { CoreClient } from './core/client';
import type { State } from './generated/core-protocol';

interface PreviewKind {
  key: string;
  field: 'save_preview' | 'deploy_preview';
  command: 'set_save_preview' | 'set_deploy_preview';
}

const SAVE: PreviewKind = { key: 'duckypad.savePreview', field: 'save_preview', command: 'set_save_preview' };
const DEPLOY: PreviewKind = { key: 'duckypad.deployPreview', field: 'deploy_preview', command: 'set_deploy_preview' };

function loadPreview(key: string): boolean | null {
  try {
    const text = localStorage.getItem(key);
    return text === 'on' ? true : text === 'off' ? false : null;
  } catch {
    return null; // storage blocked: the core's choice (on)
  }
}

function storePreview(key: string, on: boolean): void {
  try {
    localStorage.setItem(key, on ? 'on' : 'off');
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
 * A preview setting. The core starts each run with it on, so whenever its choice differs from the stored one and no
 * operation runs, the page sends the stored choice again; an operation refuses it, and its end sends it once more.
 * With nothing stored the core's choice stands.
 */
function usePreview(kind: PreviewKind, client: CoreClient, state: State | null): SavePreviewSetting {
  const [stored, setStored] = useState(() => loadPreview(kind.key));
  const value = state?.settings[kind.field] ?? null;
  const idle = !!state && !state.operation;

  useEffect(() => {
    if (stored === null || !idle || value === null || value === stored) return;
    void client.command({ name: kind.command, on: stored }, ['refused']);
  }, [client, kind, stored, value, idle]);

  return {
    value,
    busy: !!state?.operation,
    choose: (on) => {
      storePreview(kind.key, on);
      setStored(on);
    },
  };
}

/** "Show Save preview": Save to an opened folder. */
export const useSavePreview = (client: CoreClient, state: State | null) => usePreview(SAVE, client, state);

/** "Show Deploy preview" (F8 S4). */
export const useDeployPreview = (client: CoreClient, state: State | null) => usePreview(DEPLOY, client, state);
