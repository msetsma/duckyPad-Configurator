// The pad copies' folder (F8 §1, "Profile library folder"). The page stores the choice (Settings gets its
// box in S4) and gives it to the core once per page load, as `set_library_root` (null: the core's default,
// `~/.duckypad_config`). While nothing is open the core then reopens the copy edited last (F8 §8).
import { useEffect, useRef } from 'react';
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

/** Send the stored library folder once, at the first idle state; an operation refuses it, so it waits for idle. */
export function useLibraryRoot(client: CoreClient, state: State | null): void {
  const sent = useRef(false);
  const idle = !!state && !state.operation;

  useEffect(() => {
    if (sent.current || !idle) return;
    sent.current = true;
    void client.command({ name: 'set_library_root', path: loadLibraryRoot() }, ['refused']).then((reply) => {
      if (!reply.ok) sent.current = false; // refused: send it again at the next idle state
    });
  }, [client, idle]);
}
