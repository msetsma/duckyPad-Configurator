import { createMenuController } from '@ui-sdk/react/menu';
import { TabsList, TabsTab } from '@ui-sdk/react/tabs';
import { useEffect, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react';
import type { Command, ProfileSummary, Reply, State } from './generated/core-protocol';
import type { ProfileCommands } from './commands';
import { Icon } from './icons';
import { selectedProfileTab } from './pageDialog';
import { OpenProfileDialog, ProfileActions, type ProfileDialogs } from './ProfileActions';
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

/** The tab of a key event or a pointer event in the list, and its row in `State.profile_names`. */
function tabOf(target: EventTarget): { tab: HTMLElement; row: number } | null {
  if (!(target instanceof Element)) return null;
  const tab = target.closest<HTMLElement>('[role=tab][data-row]');
  return tab ? { tab, row: Number(tab.dataset.row) } : null;
}

/**
 * The navigator's profile list (F24 B2, from F18 R6): the profile commands, a filter and one tab per profile, with its
 * colour, unsaved mark, problem count and key count. The tabs belong to the frame's `Tabs`; the pad under the list is
 * their panel.
 *
 * The filter never hides the selected profile (B203), so whatever selects a profile (New, Import, a rename, Ctrl+digit,
 * the palette) shows it, and the tabs keep their tab stop. A tree from another root (Open folder, Connect) clears it.
 */
export function ProfileList({ state, busy, pending, asking, send, commands, dialogs, chooseFolder, latest }: ProfileListProps) {
  const [menu] = useState(() => createMenuController());
  const root = state?.root_path ?? '';
  const [filter, setFilter] = useState({ root, text: '' });
  if (filter.root !== root) setFilter({ root, text: '' });
  const names = state?.profile_names ?? [];
  const selected = state?.selected_profile ?? null;
  const locked = pending || !state?.editable;
  const reorder = useProfileReorder({ count: names.length, selected, disabled: busy || locked, order: names.join('\u0000'), send });
  const actions = !!state?.editable && !busy && !asking;
  const query = filter.text.trim().toLowerCase();
  const matches = (name: string) => name.toLowerCase().includes(query);
  const rows = names.flatMap((name, row) => (!query || row === selected || matches(name) ? [{ name, row }] : []));

  // A profile dialog hands the focus to the selected tab as it closes, before New or Duplicate selects the new profile:
  // the focus follows the selection off a tab it left (B209).
  useEffect(() => {
    const focused = document.activeElement;
    if (focused?.matches('.profile-tabs [role=tab][aria-selected=false]')) selectedProfileTab()?.focus();
  }, [selected]);

  // A right-click, Shift+F10 or the menu key on a tab or a key opens the profile menu for that profile, which it selects first.
  async function openMenu(event: MouseEvent<HTMLElement>) {
    const hit = tabOf(event.target);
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
    <section className="profile-list" aria-label="Profile list">
      <div className="nav-head profile-list-head">
        <h2>Profiles</h2>
        {state && names.length > 0 && <span className="profile-count" title={`A duckyPad holds up to ${state.max_profiles} profiles`}>
          {plural(names.length, 'profile')} (max {state.max_profiles})</span>}
        {state && commands && actions && (
          <ProfileActions state={state} disabled={pending} send={send} commands={commands} menu={menu}
            chooseFolder={chooseFolder} latest={latest} />
        )}
        {state && <OpenProfileDialog state={state} dialogs={dialogs} send={send} locked={busy || asking || locked} />}
      </div>
      {names.length > 0 && (
        <label className="search profile-search">
          <Icon name="search" />
          <input type="search" value={filter.text} placeholder="Filter profiles" aria-label="Filter profiles"
            onChange={(event) => setFilter({ root, text: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === 'Escape' && filter.text) { event.preventDefault(); setFilter({ root, text: '' }); }
            }} />
        </label>
      )}
      <div className="profiles scroll" onContextMenu={(event) => void openMenu(event)}>
        <TabsList className="profile-tabs" aria-label="Profiles" onKeyDown={onKeyDown} {...reorder.listProps}>
          {state && rows.map(({ name, row }) => {
            const summary: ProfileSummary | undefined = state.profile_summaries[row];
            // F8 §7: a mark on each profile that differs from the saved copy (new, renamed, edited or moved).
            const unsaved = !!state.marks.profiles[row]?.changed;
            return (
              <TabsTab key={row} value={String(row)} className="row profile-tab" disabled={locked}
                aria-describedby={summary && `profile-facts-${row}`} {...reorder.tabProps(row)}>
                <span className="swatch" style={summary && ({ background: summary.bg_color } as CSSProperties)} aria-hidden="true" />
                <span className="name">{name}</span>
                {summary && (
                  <span className="profile-marks" aria-hidden="true">
                    {unsaved && <span className="unsaved-mark" title="Unsaved changes" />}
                    {!!summary.problems && <span className="err profile-problems">{summary.problems}</span>}
                    <span className="num profile-keycount" title={plural(summary.keys, 'key')}>{summary.keys}</span>
                  </span>
                )}
                {summary && <span id={`profile-facts-${row}`} hidden>{facts(summary, unsaved)}</span>}
              </TabsTab>
            );
          })}
        </TabsList>
        {query && !names.some(matches) && <p className="profile-none">No profile matches "{filter.text.trim()}".</p>}
        {names.length === 0 && (
          <p className="profile-none">{state?.root_path ? 'No profiles yet. New profile adds one.' : 'Nothing is open.'}</p>
        )}
      </div>
    </section>
  );
}
