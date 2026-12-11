import { TabsList, TabsTab } from '@ui-sdk/react/tabs';
import type { Command, Reply, State } from './generated/core-protocol';
import { ProfileActions } from './ProfileActions';
import { useProfileReorder } from './profileReorder';

interface ProfileListProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  /** The core asks a question: the profile commands wait for its answer. */
  asking: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/** The left pane: the profile commands and one tab per profile. The tabs belong to the frame's `Tabs`. */
export function ProfileList({ state, busy, pending, asking, send }: ProfileListProps) {
  const reorder = useProfileReorder({ count: state?.profile_names.length ?? 0, selected: state?.selected_profile ?? null,
    disabled: busy || pending || !state?.editable, send });
  return (
    <aside className="profile-list" aria-label="Profile list">
      <div className="profile-list-head">
        <h2>Profiles</h2>
        {state?.editable && !busy && !asking && (
          <ProfileActions key={JSON.stringify([state.root_path, state.selected_profile, state.profile?.name])}
            state={state} disabled={pending} send={send} />
        )}
      </div>
      <TabsList className="profiles" aria-label="Profiles" onKeyDown={(event) => {
        if (reorder.onListKeyDown(event)) return;
        if (!['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown'].includes(event.key)) return;
        const tabs = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role=tab]')];
        const current = tabs.findIndex((tab) => tab === event.target);
        if (current < 0) return;
        event.preventDefault();
        const step = event.key.endsWith('Up') ? -1 : 1;
        const next = tabs[current + step];
        next?.focus();
        next?.click();
      }}>
        {state?.profile_names.map((name, index) => (
          <TabsTab key={index} disabled={pending || !state.editable} className="profile-tab" value={String(index)} {...reorder.tabProps(index)}>{name}</TabsTab>
        ))}
      </TabsList>
    </aside>
  );
}
