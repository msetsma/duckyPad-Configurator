import { createMenuController } from '@ui-sdk/react/menu';
import { TabsList, TabsTab } from '@ui-sdk/react/tabs';
import { useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react';
import type { Command, ProfileSummary, Reply, State } from './generated/core-protocol';
import type { ProfileCommands } from './commands';
import { Icon } from './icons';
import { ProfileActions, type ProfileDialogs } from './ProfileActions';
import { ProfileKeys } from './ProfileKeys';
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
  /** The profile commands (`commands.ts`), there whenever `state` is. */
  commands: ProfileCommands | null;
  dialogs: ProfileDialogs;
  chooseFolder: (title: string) => Promise<string | null>;
  /** The core's newest state; after a reply it holds the state that reply caused (client rule 4). */
  latest: () => State | null;
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`;

function facts(summary: ProfileSummary): string {
  const keys = plural(summary.keys, 'key');
  return summary.problems ? `${keys}, ${plural(summary.problems, 'problem')}: Save stops on them` : keys;
}

/** The tab of a key event or a pointer event in the list, and its row in `State.profile_names`. */
function tabOf(target: EventTarget): { tab: HTMLElement; row: number } | null {
  const tab = target instanceof Element ? target.closest<HTMLElement>('[role=tab][data-row]') : null;
  return tab ? { tab, row: Number(tab.dataset.row) } : null;
}

/**
 * The left pane (F18 R6): the profile commands, a search box and one tab per profile, with its colour, key count and
 * problem count. The open profile lists its keys under its tab. The tabs belong to the frame's `Tabs`.
 */
export function ProfileList({ state, busy, pending, asking, send, commands, dialogs, chooseFolder, latest }: ProfileListProps) {
  const [menu] = useState(() => createMenuController());
  const [filter, setFilter] = useState('');
  const names = state?.profile_names ?? [];
  const selected = state?.selected_profile ?? null;
  const locked = pending || !state?.editable;
  const reorder = useProfileReorder({ count: names.length, selected, disabled: busy || locked, send });
  const actions = !!state?.editable && !busy && !asking;
  const query = filter.trim().toLowerCase();
  const rows = names.flatMap((name, row) => (!query || name.toLowerCase().includes(query) ? [{ name, row }] : []));

  // A right-click, Shift+F10 or the menu key on a tab opens the profile menu for that profile, which it selects first.
  async function openMenu(event: MouseEvent<HTMLElement>) {
    const hit = tabOf(event.target);
    if (!hit || !actions || pending) return;
    event.preventDefault();
    if (hit.row !== selected && !(await send({ name: 'select_profile', index: hit.row }))?.ok) return;
    void menu.open({ anchor: hit.tab });
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (reorder.onListKeyDown(event) || (event.key !== 'PageUp' && event.key !== 'PageDown')) return;
    const tabs = [...event.currentTarget.querySelectorAll<HTMLElement>('[role=tab]')];
    const current = tabs.indexOf(event.target as HTMLElement);
    if (current < 0) return;
    event.preventDefault();
    const next = tabs[current + (event.key === 'PageUp' ? -1 : 1)];
    next?.focus();
    next?.click();
  }

  return (
    <aside className="profile-list" aria-label="Profile list">
      <div className="profile-list-head">
        <h2>Profiles</h2>
        {state && names.length > 0 && <span className="profile-count">{names.length} of {state.max_profiles}</span>}
        {state && commands && actions && (
          <ProfileActions state={state} disabled={pending} send={send} commands={commands} dialogs={dialogs} menu={menu}
            chooseFolder={chooseFolder} latest={latest} />
        )}
      </div>
      {names.length > 0 && (
        <label className="profile-search">
          <Icon name="search" />
          <input type="search" value={filter} placeholder="Filter profiles" aria-label="Filter profiles"
            onChange={(event) => setFilter(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Escape' && filter) { event.preventDefault(); setFilter(''); } }} />
        </label>
      )}
      <TabsList className="profiles" aria-label="Profiles" onKeyDown={onKeyDown} onContextMenu={(event) => void openMenu(event)}>
        {state && rows.map(({ name, row }) => {
          const summary: ProfileSummary | undefined = state.profile_summaries[row];
          const open = row === selected ? state.profile : null;
          return (
            <div key={row} role="none" className="profile-row" data-open={open ? '' : undefined}
              data-problems={summary?.problems ? '' : undefined}>
              <TabsTab value={String(row)} className="profile-tab" disabled={locked}
                aria-describedby={summary && `profile-facts-${row}`}
                style={summary && ({ '--swatch': summary.bg_color } as CSSProperties)} {...reorder.tabProps(row)}>{name}</TabsTab>
              {summary && (
                <>
                  <span className="profile-marks" aria-hidden="true">
                    {summary.problems > 0 && <span className="profile-problems"><Icon name="alert" />{summary.problems}</span>}
                    <span className="profile-keycount">{plural(summary.keys, 'key')}</span>
                  </span>
                  <span id={`profile-facts-${row}`} hidden>{facts(summary)}</span>
                </>
              )}
              {open && <ProfileKeys state={state} profile={open} disabled={locked} send={send} />}
            </div>
          );
        })}
      </TabsList>
      {query && rows.length === 0 && <p className="profile-none">No profile matches "{filter.trim()}".</p>}
      {state?.profile && (
        <div className="profile-legend" aria-hidden="true">
          <span><i className="press-mark" />Press script</span>
          <span><i className="release-mark" />Release script</span>
          <span><b>1</b>Errors</span>
        </div>
      )}
    </aside>
  );
}
