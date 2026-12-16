import { createMenuController } from '@ui-sdk/react/menu';
import { TabsList, TabsTab } from '@ui-sdk/react/tabs';
import { useEffect, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react';
import type { Command, ProfileSummary, Reply, State } from './generated/core-protocol';
import type { ProfileCommands } from './commands';
import { Icon } from './icons';
import { selectedProfileTab } from './pageDialog';
import { OpenProfileDialog, ProfileActions, type ProfileDialogs } from './ProfileActions';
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

function facts(summary: ProfileSummary, unsaved: boolean): string {
  const keys = plural(summary.keys, 'key') + (unsaved ? ', unsaved changes' : '');
  if (summary.problems === null) return `${keys}, scripts not checked yet`;
  return summary.problems ? `${keys}, ${plural(summary.problems, 'problem')}: Save stops on them` : keys;
}

/** The keys that move between the tabs: the tabs' own and the list's PageUp and PageDown. */
const MOVE_KEYS = new Set(['ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown']);

/**
 * The tab of a key event or a pointer event in the list, and its row in `State.profile_names`. An event in the open
 * profile's keys is the selected tab's.
 */
function tabOf(target: EventTarget, list: HTMLElement): { tab: HTMLElement; row: number } | null {
  if (!(target instanceof Element)) return null;
  const tab = target.closest<HTMLElement>('[role=tab][data-row]')
    ?? (target.closest('.profile-keys') ? list.querySelector<HTMLElement>('[role=tab][data-row][aria-selected=true]') : null);
  return tab ? { tab, row: Number(tab.dataset.row) } : null;
}

/**
 * The left pane (F18 R6): the profile commands, a search box and one tab per profile, with its colour, key count and
 * problem count. The open profile lists its keys under its tab. The tabs belong to the frame's `Tabs`.
 *
 * The filter never hides the selected profile (B203), so whatever selects a profile (New, Import, a rename, Ctrl+digit,
 * the palette) shows it, and the tabs keep their tab stop. A tree from another root (Open folder, Connect) clears it.
 *
 * The tablist holds only tabs (B205): the open profile's keys sit beside it in the same grid, in a row of their own
 * under the open tab, which the tablist leaves empty (`grid-template-rows: subgrid`).
 */
export function ProfileList({ state, busy, pending, asking, send, commands, dialogs, chooseFolder, latest }: ProfileListProps) {
  const [menu] = useState(() => createMenuController());
  const root = state?.root_path ?? '';
  const [filter, setFilter] = useState({ root, text: '' });
  if (filter.root !== root) setFilter({ root, text: '' });
  const names = state?.profile_names ?? [];
  const selected = state?.selected_profile ?? null;
  const locked = pending || !state?.editable;
  const reorder = useProfileReorder({ count: names.length, selected, disabled: busy || locked, send });
  const actions = !!state?.editable && !busy && !asking;
  const query = filter.text.trim().toLowerCase();
  const matches = (name: string) => name.toLowerCase().includes(query);
  const rows = names.flatMap((name, row) => (!query || row === selected || matches(name) ? [{ name, row }] : []));
  const openAt = state?.profile ? rows.findIndex(({ row }) => row === selected) : -1;

  // A profile dialog hands the focus to the selected tab as it closes, before New or Duplicate selects the new profile:
  // the focus follows the selection off a tab it left (B209).
  useEffect(() => {
    const focused = document.activeElement;
    if (focused?.matches('.profile-tabs [role=tab][aria-selected=false]')) selectedProfileTab()?.focus();
  }, [selected]);

  // A right-click, Shift+F10 or the menu key on a tab or a key opens the profile menu for that profile, which it selects first.
  async function openMenu(event: MouseEvent<HTMLElement>) {
    const hit = tabOf(event.target, event.currentTarget);
    if (!hit || !actions || pending) return;
    event.preventDefault();
    if (hit.row !== selected && !(await send({ name: 'select_profile', index: hit.row }))?.ok) return;
    void menu.open({ anchor: hit.tab });
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    // The tabs are off until the reply: a disabled tab still takes the focus, which would leave the selection (B204).
    if (locked && MOVE_KEYS.has(event.key)) {
      event.preventDefault();
      return;
    }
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
          <ProfileActions state={state} disabled={pending} send={send} commands={commands} menu={menu}
            chooseFolder={chooseFolder} latest={latest} />
        )}
        {state && <OpenProfileDialog state={state} dialogs={dialogs} send={send} locked={busy || asking || locked} />}
      </div>
      {names.length > 0 && (
        <label className="profile-search">
          <Icon name="search" />
          <input type="search" value={filter.text} placeholder="Filter profiles" aria-label="Filter profiles"
            onChange={(event) => setFilter({ root, text: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === 'Escape' && filter.text) { event.preventDefault(); setFilter({ root, text: '' }); }
            }} />
        </label>
      )}
      <div className="profiles" onContextMenu={(event) => void openMenu(event)}
        style={{ '--open-row': openAt + 1 } as CSSProperties}>
        {openAt >= 0 && <div className="profile-open" aria-hidden="true" />}
        <TabsList className="profile-tabs" aria-label="Profiles" onKeyDown={onKeyDown}
          style={{ gridRow: `1 / ${openAt >= 0 ? `calc(${rows.length + 1} + var(--keys-rows))` : Math.max(1, rows.length) + 1}` }}>
          {state && rows.map(({ name, row }, at) => {
            const summary: ProfileSummary | undefined = state.profile_summaries[row];
            // F8 §7: a mark on each profile that differs from the saved copy (new, renamed, edited or moved).
            const unsaved = !!state.marks.profiles[row]?.changed;
            return (
              <div key={row} role="none" className="profile-row" data-open={at === openAt ? '' : undefined}
                data-problems={summary?.problems ? '' : undefined} data-unsaved={unsaved ? '' : undefined} style={{ gridRow: openAt >= 0 && at > openAt ? `calc(${at + 1} + var(--keys-rows))` : at + 1 }}>
                <TabsTab value={String(row)} className="profile-tab" disabled={locked}
                  aria-describedby={summary && `profile-facts-${row}`}
                  style={summary && ({ '--swatch': summary.bg_color } as CSSProperties)} {...reorder.tabProps(row)}>{name}</TabsTab>
                {summary && (
                  <>
                    <span className="profile-marks" aria-hidden="true">
                      {unsaved && <span className="unsaved-mark" title="Unsaved changes" />}
                      {!!summary.problems && <span className="profile-problems"><Icon name="alert" />{summary.problems}</span>}
                      <span className="profile-keycount">{plural(summary.keys, 'key')}</span>
                    </span>
                    <span id={`profile-facts-${row}`} hidden>{facts(summary, unsaved)}</span>
                  </>
                )}
              </div>
            );
          })}
        </TabsList>
        {state?.profile && openAt >= 0 && <ProfileKeys state={state} profile={state.profile} disabled={locked} send={send} />}
      </div>
      {query && !names.some(matches) && <p className="profile-none">No profile matches "{filter.text.trim()}".</p>}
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
