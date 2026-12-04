// The spike page: one screen with a control per check (S2 to S10). It holds no profile data of its own (rule 1):
// it renders the core's last `state` message and sends commands.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { KeyGrid, slotKind, type Key } from './KeyGrid';
import { ScriptEditor } from './ScriptEditor';
import * as core from './transport';
import type { Msg, ShellInfo } from './transport';

type State = {
  version: number;
  operation: string | null;
  unsaved: boolean;
  root: string;
  device_type: number;
  local_dir: boolean;
  visible: number[];
  profiles: string[];
  selected: number | null;
  keys: Key[];
};

type Question = { id: number; kind: string; title: string | null; message: string | null };

type SwapCheck = { a: number; b: number; nameA: string | null; nameB: string | null };

const MAX_LOG = 400;

export function App() {
  const [hello, setHello] = useState<Msg | null>(null);
  const [state, setState] = useState<State | null>(null);
  const [status, setStatus] = useState('');
  const [questions, setQuestions] = useState<Question[]>([]);
  const [closeAsk, setCloseAsk] = useState(false);
  const [notice, setNotice] = useState('');
  const [log, setLog] = useState<string[]>([]);
  const [result, setResult] = useState<Msg | null>(null);
  const [shell, setShell] = useState<ShellInfo | null>(null);
  const [usableMs, setUsableMs] = useState<number | null>(null);
  const [pageTheme, setPageTheme] = useState(matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const [winTheme, setWinTheme] = useState('?');
  const [slot, setSlot] = useState<number | null>(null);
  const [check, setCheck] = useState<{ ok: boolean; text: string; line: number | null } | null>(null);
  const [swaps, setSwaps] = useState({ ok: 0, bad: 0, refused: 0, pairs: {} as Record<string, number> });
  const [edits, setEdits] = useState({ sent: 0, refused: 0, accepted: 0 });
  const [ticks, setTicks] = useState(0);
  const [garbage, setGarbage] = useState(0);
  const [frameGap, setFrameGap] = useState({ last: 0, worst: 0 });
  const [coreExit, setCoreExit] = useState<string | null>(null);

  const swapCheck = useRef<SwapCheck | null>(null);
  const editIds = useRef(new Set<number>());
  const pendingText = useRef<{ slot: number; text: string; timer: number } | null>(null);
  const stateRef = useRef<State | null>(null);
  stateRef.current = state;

  const addLog = useCallback((line: string) => setLog((l) => [...l.slice(-MAX_LOG + 1), line]), []);

  // Messages from the core.
  useEffect(() => {
    const unlisten: Promise<() => void>[] = [];
    unlisten.push(
      core.onCore((msg) => {
        switch (msg.type) {
          case 'hello':
            setHello(msg);
            break;
          case 'state':
            setState(msg as unknown as State);
            if (swapCheck.current) verifySwap(msg as unknown as State);
            break;
          case 'status':
            setStatus(msg.text);
            addLog(`status: ${msg.text}`);
            break;
          case 'progress':
            addLog(`progress: ${msg.text}`);
            break;
          case 'question':
            onQuestion(msg as unknown as Question);
            break;
          case 'op_done':
            addLog(`op_done ${msg.name} in ${msg.seconds} s; questions: ${JSON.stringify(msg.questions)}`);
            setResult(msg);
            break;
          case 'close_reply':
            if (msg.verdict === 'refused') setNotice(`Close refused: "${msg.operation}" is running.`);
            if (msg.verdict === 'ask') setCloseAsk(true);
            break;
          case 'tick':
            setTicks((t) => t + 1);
            break;
          case 'reply':
            if (editIds.current.has(msg.id)) {
              editIds.current.delete(msg.id);
              setEdits((e) => (msg.ok ? { ...e, accepted: e.accepted + 1 } : { ...e, refused: e.refused + 1 }));
            } else if (!msg.ok) {
              addLog(`refused/failed: ${msg.error}`);
            }
            break;
        }
      }),
    );
    unlisten.push(core.onShell('core-log', (line) => addLog(`core: ${line}`)));
    unlisten.push(core.onShell('core-garbage', (line) => { setGarbage((g) => g + 1); addLog(`NOT JSON on stdout: ${line}`); }));
    unlisten.push(core.onShell('core-exit', (code) => setCoreExit(`core exited, code ${code}`)));
    unlisten.push(core.windowTheme(setWinTheme));
    const media = matchMedia('(prefers-color-scheme: dark)');
    const onMedia = () => setPageTheme(media.matches ? 'dark' : 'light');
    media.addEventListener('change', onMedia);
    // Listeners first, then hello: the core answers with hello and the first state.
    Promise.all(unlisten).then(() => core.send({ type: 'hello' }));
    return () => {
      media.removeEventListener('change', onMedia);
      unlisten.forEach((p) => p.then((f) => f()));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // S1: time from shell start to the first state on screen.
  useEffect(() => {
    if (state && usableMs === null) core.shellInfo().then((info) => { setShell(info); setUsableMs(info.since_start_ms); });
  }, [state, usableMs]);

  // S7: the page must stay responsive while the core works. Track the longest gap between animation frames.
  useEffect(() => {
    let last = performance.now();
    let id = 0;
    const frame = (now: number) => {
      const gap = now - last;
      last = now;
      setFrameGap((f) => (gap > f.worst + 1 || Math.abs(gap - f.last) > 4 ? { last: Math.round(gap), worst: Math.max(f.worst, Math.round(gap)) } : f));
      id = requestAnimationFrame(frame);
    };
    id = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(id);
  }, []);

  const onQuestion = (q: Question) => {
    if (q.kind === 'askdirectory') {
      core.pickFolder().then((path) => core.answer(q.id, path));
    } else if (q.kind === 'askopenfilename') {
      core.pickFile(q.title ?? 'Select a file').then((path) => core.answer(q.id, path));
    } else {
      setQuestions((qs) => [...qs, q]);
    }
  };

  const reply = (q: Question, value: unknown) => {
    setQuestions((qs) => qs.filter((x) => x.id !== q.id));
    void core.answer(q.id, value);
  };

  const keys = useMemo(() => new Map((state?.keys ?? []).map((k) => [k.slot, k])), [state]);
  const visible = useMemo(() => new Set(state?.visible ?? []), [state]);
  const busy = state?.operation ?? null;
  const shownKey = slot !== null ? keys.get(slot) : undefined;

  const verifySwap = (s: State) => {
    const c = swapCheck.current!;
    swapCheck.current = null;
    const byslot = new Map(s.keys.map((k) => [k.slot, k.name]));
    const good = (byslot.get(c.a) ?? null) === c.nameB && (byslot.get(c.b) ?? null) === c.nameA;
    const pair = [slotKind(c.a), slotKind(c.b)].sort().join('↔');
    setSwaps((w) => ({ ...w, ok: w.ok + (good ? 1 : 0), bad: w.bad + (good ? 0 : 1), pairs: { ...w.pairs, [pair]: (w.pairs[pair] ?? 0) + (good ? 1 : 0) } }));
  };

  const swap = async (a: number, b: number) => {
    const names = (s: number) => keys.get(s)?.name ?? null;
    const check: SwapCheck = { a, b, nameA: names(a), nameB: names(b) };
    swapCheck.current = check; // the core sends the reply, then the new state
    const r = await core.cmd('swap', { a, b });
    if (!r.ok) {
      swapCheck.current = null;
      setSwaps((w) => ({ ...w, refused: w.refused + 1 }));
    }
    if (r.ok && slot === a) setSlot(b);
  };

  const flushEdit = async () => {
    const p = pendingText.current;
    if (!p) return;
    pendingText.current = null;
    clearTimeout(p.timer);
    const r = await core.cmd('set_script', { slot: p.slot, text: p.text });
    if (!r.ok) setNotice(`Edit refused: ${r.error}`);
  };

  const onEdit = (text: string) => {
    if (slot === null) return;
    if (pendingText.current) clearTimeout(pendingText.current.timer);
    pendingText.current = { slot, text, timer: window.setTimeout(flushEdit, 300) };
    core.cmd('check_script', { text }).then((r) => r.ok && setCheck(r.result));
  };

  useEffect(() => {
    setCheck(null);
    if (shownKey) core.cmd('check_script', { text: shownKey.script }).then((r) => r.ok && setCheck(r.result));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slot, state?.selected]);

  const run = async (name: string, args: Msg = {}) => {
    await flushEdit(); // the page's pending text reaches the core before any operation (phase 3, part 8)
    setFrameGap({ last: 0, worst: 0 });
    const r = await core.cmd(name, args);
    setResult(r);
    return r;
  };

  const saveWithEdits = async () => {
    await flushEdit();
    setEdits({ sent: 0, refused: 0, accepted: 0 });
    setFrameGap({ last: 0, worst: 0 });
    const saving = core.cmd('save', { slow_ms: 150 });
    for (let i = 0; i < 100; i++) {
      editIds.current.add(core.cmdNoWait('swap', { a: 0, b: 1 }));
      setEdits((e) => ({ ...e, sent: e.sent + 1 }));
    }
    setResult(await saving);
  };

  const q = questions[0];
  return (
    <div className="app">
      <header>
        <strong>duckyPad F2 spike</strong>
        <span>core {hello ? `pid ${hello.pid}${hello.frozen ? ' (frozen)' : ' (source)'} protocol ${hello.protocol}` : 'starting…'}</span>
        <span>usable after {usableMs ?? '…'} ms</span>
        <span>theme: page {pageTheme}, window {winTheme}</span>
        <span className={busy ? 'busy' : ''}>{busy ? `running: ${busy}` : 'idle'}</span>
        <span>{state?.unsaved ? 'unsaved edits' : 'no unsaved edits'}</span>
        <span>frame gap {frameGap.last} ms (worst {frameGap.worst})</span>
        {coreExit && <span className="bad">{coreExit}</span>}
        {shell?.core_error && <span className="bad">{shell.core_error}</span>}
      </header>

      <div className="toolbar">
        <fieldset>
          <legend>S7/S8 local folder</legend>
          <button onClick={() => run('make_demo')} disabled={!!busy}>Make demo folder</button>
          <button onClick={() => run('open_folder')} disabled={!!busy}>Open folder</button>
          <button onClick={() => run('save')} disabled={!state?.local_dir || !!busy}>Save</button>
          <button onClick={() => run('save', { slow_ms: 300 })} disabled={!state?.local_dir || !!busy}>Save slowly</button>
          <button onClick={saveWithEdits} disabled={!state?.local_dir || !!busy}>Save + 100 edits</button>
          <button onClick={() => state?.selected != null && core.cmd('remove_profile', { index: state.selected })}>Remove profile</button>
        </fieldset>
        <fieldset>
          <legend>S5/S6/S9/S10</legend>
          <button onClick={() => run('folder_loop', { count: 50 })} disabled={!!busy}>Folder dialog ×50</button>
          <button onClick={() => run('fake_job', { seconds: 10 })} disabled={!!busy}>Fake 10 s job</button>
          <button onClick={() => run('device_query', { rounds: 20 })} disabled={!!busy}>Device query ×20 (read-only)</button>
          <button onClick={() => { setTicks(0); void run('log_flood', { lines: 500 }); }} disabled={!!busy}>Log flood ×500</button>
        </fieldset>
        <fieldset>
          <legend>S8 window dies</legend>
          <button onClick={() => location.reload()}>Reload page</button>
          <button onClick={() => core.crashShell()}>Crash shell</button>
        </fieldset>
      </div>

      <div className="counters">
        <span>swaps ok {swaps.ok}, wrong {swaps.bad}, refused {swaps.refused} {JSON.stringify(swaps.pairs)}</span>
        <span>edits during Save: sent {edits.sent}, refused {edits.refused}, accepted {edits.accepted}</span>
        <span>log ticks {ticks}, non-JSON stdout lines {garbage}</span>
        <span>status: {status}</span>
      </div>
      {notice && <div className="notice" onClick={() => setNotice('')}>{notice} (click to hide)</div>}

      <main>
        <div className="left">
          <div className="profiles">
            {state?.profiles.length ? (
              state.profiles.map((name, i) => (
                <button key={i} className={i === state.selected ? 'active' : ''} onClick={() => core.cmd('select_profile', { index: i }).then(() => setSlot(null))}>
                  {name}
                </button>
              ))
            ) : (
              <em>No folder open. "Make demo folder", then "Open folder".</em>
            )}
            {state?.root && <small>{state.root}</small>}
          </div>
          <KeyGrid keys={keys} visible={visible} selected={slot} onSelect={setSlot} onSwap={swap} />
        </div>
        <div className="right">
          <h3>Script {slot !== null ? `of slot ${slot}` : ''} {shownKey ? `(${shownKey.name ?? 'no name'})` : slot !== null ? '(empty slot)' : '(select a key)'}</h3>
          <ScriptEditor
            docKey={`${state?.selected}/${slot}/${shownKey ? 'k' : 'e'}`}
            text={shownKey?.script ?? ''}
            errorLine={check?.line ?? null}
            onChange={onEdit}
          />
          <div className={check?.ok === false ? 'check bad' : 'check'}>{check ? `${check.text}${check.line ? ` (line ${check.line})` : ''}` : ''}</div>
          <h3>Last result</h3>
          <pre className="result">{result ? JSON.stringify(result, null, 1) : ''}</pre>
          <h3>Log</h3>
          <pre className="log">{log.slice(-120).join('\n')}</pre>
        </div>
      </main>

      {q && (
        <div className="modal">
          <div className="dialog">
            <h2>{q.title ?? q.kind}</h2>
            <p>{q.message}</p>
            <small>question {q.id}: {q.kind}</small>
            <div className="buttons">
              {q.kind.startsWith('ask') ? (
                <>
                  <button autoFocus onClick={() => reply(q, true)}>{q.kind === 'askokcancel' ? 'OK' : 'Yes'}</button>
                  <button onClick={() => reply(q, false)}>{q.kind === 'askokcancel' ? 'Cancel' : 'No'}</button>
                </>
              ) : (
                <button autoFocus onClick={() => reply(q, null)}>OK</button>
              )}
            </div>
          </div>
        </div>
      )}

      {closeAsk && (
        <div className="modal">
          <div className="dialog">
            <h2>Unsaved edits</h2>
            <p>Close the app and lose the edits?</p>
            <div className="buttons">
              <button onClick={() => core.forceClose()}>Close</button>
              <button autoFocus onClick={() => setCloseAsk(false)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
