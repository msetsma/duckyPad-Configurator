// Import and Export as both the app menu and the profile menu run them (slice 4.7, F18 R6).
import type { Command, Reply, State } from './generated/core-protocol';

export const EXPORT_LOCATION = 'Export Location';

type Send = (command: Command) => Promise<Reply | null> | void;

/** Import a profile zip, then select the profile, which the core adds at the end (PR-19, owner 6.4). */
export async function importProfile(state: State, send: Send, latest: () => State | null): Promise<void> {
  const before = state.profile_names.length;
  const reply = await send({ name: 'import_profile' });
  const after = reply?.ok ? latest()?.profile_names : null;
  if (after && after.length === before + 1) await send({ name: 'select_profile', index: after.length - 1 });
}
