import { Button as UiButton } from '@ui-sdk/react/button';
import { useLayoutEffect, useRef, useState } from 'react';
import { Button } from './Button';
import type { Command, Reply, SnippetView, State } from './generated/core-protocol';
import { oneLine } from './keyClipboard';

interface Actions {
  locked: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

export function SnippetLibrary({ state, locked, send }: Actions & { state: State }) {
  const slot = state.editable && state.profile ? state.selected_key : null;
  const key = state.profile?.keys.find((item) => item.slot === slot);
  const clip = state.clipboard;
  const [source, setSource] = useState('key');
  const fromClip = !!clip && (!key || source === 'clipboard');
  const [name, setName] = useState('');
  const save = async () => {
    if (locked || !name.trim() || (!key && !clip)) return;
    const result = await send({ name: 'save_snippet', slot: fromClip ? null : slot, snippet_name: name });
    if (result?.ok) setName('');
  };

  return <>
    <div className="snippet-heading">
      <h3>Snippet library</h3>
      <p className="inspector-hint">Save a key and both scripts on this computer to reuse across profiles.</p>
    </div>
    {key || clip ? (
      <form className="snippet-form" onSubmit={(event) => { event.preventDefault(); void save(); }}>
        <select aria-label="Save from" value={fromClip ? 'clipboard' : 'key'} className="builder-input"
          disabled={locked || !key || !clip} onChange={(event) => setSource(event.target.value)}>
          {key && <option value="key">Selected key · {oneLine(key.name, key.name_line2)}</option>}
          {clip && <option value="clipboard">Clipboard · {oneLine(clip.name, clip.name_line2)}</option>}
        </select>
        <input className="builder-input" aria-label="Snippet name" placeholder="Snippet name" value={name}
          disabled={locked} onChange={(event) => setName(event.target.value)} />
        <Button type="submit" tier="primary" disabled={locked || !name.trim()}>Save snippet</Button>
      </form>
    ) : <p className="inspector-hint">Select a key to save it here.</p>}
    {state.snippets.length > 0 && <>
      <div className="snippet-summary">
        <h4>Saved snippets ({state.snippets.length})</h4>
        <p className="inspector-hint">{slot === null ? 'Select a slot to insert a snippet.' :
          key ? `Insert replaces ${oneLine(key.name, key.name_line2)}. Undo paste brings it back.` :
            'Insert into the selected empty slot.'}</p>
      </div>
      <ul className="snippets" aria-label="Saved snippets">
        {state.snippets.map((item) => <SnippetRow key={item.id} item={item} slot={slot} locked={locked} send={send} />)}
      </ul>
    </>}
  </>;
}

function SnippetRow({ item, slot, locked, send }: Actions & { item: SnippetView; slot: number | null }) {
  const [mode, setMode] = useState<'rename' | 'remove' | null>(null);
  const [draft, setDraft] = useState('');
  const { id, name } = item;
  const renameButton = useRef<HTMLButtonElement>(null);
  const removeButton = useRef<HTMLButtonElement>(null);
  const previous = useRef(mode);
  // Leaving an inline form replaces its focused control. Keep the keyboard in this row.
  useLayoutEffect(() => {
    if (!mode && previous.current) {
      (previous.current === 'rename' ? renameButton : removeButton).current?.focus();
    }
    previous.current = mode;
  }, [mode]);
  const rename = async () => {
    if (locked || !draft.trim()) return;
    if ((await send({ name: 'rename_snippet', id, snippet_name: draft }))?.ok) setMode(null);
  };
  const cancel = <Button tier="quiet" className="small" autoFocus={mode === 'remove'}
    disabled={locked} onClick={() => setMode(null)}>Cancel</Button>;
  return (
    <li aria-label={name}>
      <strong>{name}</strong>
      <div className="snippet-look">
        <span className="snippet-swatch" data-inherited={item.color === null || undefined}
          style={{ backgroundColor: item.color ?? undefined }} aria-hidden="true" />
        <span>{oneLine(item.key_name, item.key_name_line2)}</span>
        <span className="snippet-color">{item.color ?? 'Profile color'}</span>
      </div>
      {mode === 'rename' ? (
        <form className="snippet-actions" onSubmit={(event) => { event.preventDefault(); void rename(); }}>
          <input autoFocus className="builder-input" aria-label="New snippet name" value={draft} disabled={locked}
            onChange={(event) => setDraft(event.target.value)} />
          <Button type="submit" className="small" disabled={locked || !draft.trim()}>Apply</Button>
          {cancel}
        </form>
      ) : mode === 'remove' ? <>
        <p className="snippet-warning">Remove this snippet permanently?</p>
        <div className="snippet-actions">
          <Button tier="danger" className="small" disabled={locked}
            onClick={() => void send({ name: 'remove_snippet', id })}>Remove permanently</Button>
          {cancel}
        </div>
      </> : (
        <div className="snippet-actions">
          <UiButton render={<Button className="small" />} focusableWhenDisabled={slot !== null}
            disabled={locked || slot === null}
            onClick={() => slot !== null && void send({ name: 'insert_snippet', id, slot })}>Insert</UiButton>
          <Button ref={renameButton} className="small" tier="quiet" disabled={locked}
            onClick={() => { setDraft(name); setMode('rename'); }}>Rename</Button>
          <Button ref={removeButton} className="small" tier="quiet" disabled={locked} onClick={() => setMode('remove')}>Remove</Button>
        </div>
      )}
    </li>
  );
}
