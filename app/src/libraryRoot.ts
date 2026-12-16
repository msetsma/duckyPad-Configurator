// The pad copies' folder (F8 §1, Settings "Profile library folder"). The page stores the choice and gives it to the
// core once per page load, as `set_library_root` (null: the core's default, `~/.duckypad_config`). While nothing is
// open the core then reopens the copy edited last (F8 §8). A change in Settings is stored and sent at once; it moves
// and deletes nothing, and the pad list then shows the new folder's copies.
import { useEffect, useRef, useState } from 'react';
import type { CoreClient } from './core/client';
import type { State } from './generated/core-protocol';

const KEY = 'duckypad.libraryRoot';

function loadLibraryRoot(): string | null {
  try {
    const text = localStorage.getItem(KEY);
    return text ? text : null;
  } catch {
    return null; // storage blocked: the core's default folder
  }
}

function storeLibraryRoot(path: string | null): void {
  try {
    if (path) localStorage.setItem(KEY, path);
    else localStorage.removeItem(KEY);
  } catch {
    // Not stored; the core still keeps it until the app ends.
  }
}

export interface LibraryRootSetting {
  /** The core's folder, null before the first state. */
  value: string | null;
  /** The user chose a folder (false: the core's default). */
  chosen: boolean;
  /** An operation runs: the core refuses the change until it ends. */
  busy: boolean;
  /** Store and send a folder; null goes back to the default. */
  choose: (path: string | null) => void;
}

/** Send the stored library folder once, at the first idle state; an operation refuses it, so it waits for idle. */
export function useLibraryRoot(client: CoreClient, state: State | null): LibraryRootSetting {
  const sent = useRef(false);
  const [stored, setStored] = useState(loadLibraryRoot);
  const idle = !!state && !state.operation;

  useEffect(() => {
    if (sent.current || !idle) return;
    sent.current = true;
    void client.command({ name: 'set_library_root', path: loadLibraryRoot() }, ['refused']).then((reply) => {
      if (!reply.ok) sent.current = false; // refused: send it again at the next idle state
    });
  }, [client, idle]);

  return {
    value: state?.settings.library_root ?? null,
    chosen: stored !== null,
    busy: !!state?.operation,
    choose: (path) => {
      storeLibraryRoot(path);
      setStored(path);
      void client.command({ name: 'set_library_root', path }, ['refused']);
    },
  };
}
