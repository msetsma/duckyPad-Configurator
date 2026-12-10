// The number of backups Save keeps (checklist B23, feature F10). The core reads its default from
// DUCKYPAD_BACKUP_KEEP at start; the user can also set it here. The page stores the
// choice like the theme (`theme.ts`) and the core holds it for Save (`set_backup_keep`,
// `State.settings.backup_keep`).
import { useEffect, useState } from 'react';
import type { CoreClient } from './core/client';
import type { State } from './generated/core-protocol';

const KEY = 'duckypad.backupKeep';

/** The largest count the box takes; the core takes any whole number from 1, as DUCKYPAD_BACKUP_KEEP does. */
export const BACKUP_KEEP_MAX = 9999;

/** A whole number from 1 to `BACKUP_KEEP_MAX`, or null. */
export function parseBackupKeep(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const keep = Number(trimmed);
  return keep >= 1 && keep <= BACKUP_KEEP_MAX ? keep : null;
}

function loadBackupKeep(): number | null {
  try {
    const text = localStorage.getItem(KEY);
    return text === null ? null : parseBackupKeep(text);
  } catch {
    return null; // storage blocked: the core's count (DUCKYPAD_BACKUP_KEEP or 20)
  }
}

function saveBackupKeep(keep: number): void {
  try {
    localStorage.setItem(KEY, String(keep));
  } catch {
    // Not stored; the core still keeps it until the app ends.
  }
}

export interface BackupKeep {
  /** The core's count, null before the first state. */
  value: number | null;
  /** An operation runs: the core refuses a new count until it ends, and a running Save prunes with the old one. */
  busy: boolean;
  choose: (keep: number) => void;
}

/**
 * The kept backup count. The core starts each run with DUCKYPAD_BACKUP_KEEP or 20, so whenever its
 * count differs from the stored choice and no operation runs, the page sends the choice again; an
 * operation refuses it, and its end sends it once more. With nothing stored the core's count stands.
 */
export function useBackupKeep(client: CoreClient, state: State | null): BackupKeep {
  const [stored, setStored] = useState(loadBackupKeep);
  const value = state?.settings.backup_keep ?? null;
  const idle = !!state && !state.operation;

  useEffect(() => {
    if (stored === null || !idle || value === null || value === stored) return;
    void client.command({ name: 'set_backup_keep', keep: stored }, ['refused']);
  }, [client, stored, value, idle]);

  return {
    value,
    busy: !!state?.operation,
    choose: (keep) => {
      saveBackupKeep(keep);
      setStored(keep);
    },
  };
}
