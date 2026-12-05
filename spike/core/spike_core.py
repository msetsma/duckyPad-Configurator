"""F2 phase 1 spike: the Python core as a sidecar process, JSON lines over stdio. THROWAWAY, never merges.

One JSON object per line in each direction. stdout carries only protocol lines:
``main`` duplicates fd 1 for the protocol and points fd 1 itself at stderr, so
``print``, ``console_log`` (which writes to ``sys.stdout``) and C libraries can
no longer corrupt the stream (check S10).

Threads: the main thread reads stdin; one flow thread runs every command that
reads or changes the session, in order. A question from a flow (askyesno and
the like) is sent to the UI and the flow thread blocks until the answer comes.
``ui_gone`` (page reload) or end of file on stdin (shell gone) answers every
pending question with None, which the bridge turns into No / cancel / ''. On
end of file the flow thread finishes the running command (a Save that has
started its writes completes), then the process exits.

Run from source with ``src`` on the import path (``PYTHONPATH=src``); the frozen
build gets it from ``pyinstaller --paths src``.

In:  {"type":"hello"} {"type":"ui_gone"} {"type":"close_request"}
     {"type":"answer","id":n,"value":...}
     {"type":"cmd","id":n,"name":"...","args":{...}}
Out: {"type":"hello",...} {"type":"state",...} {"type":"reply","id":n,"ok":bool,...}
     {"type":"question","id":n,"kind":"askyesno",...} {"type":"status","text":...}
     {"type":"op_done","name":...,"questions":[...],...} {"type":"close_reply","verdict":...}
"""

import io
import itertools
import json
import os
import queue
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, TextIO

from platformdirs import user_data_dir

from dpconfig.adapters import profile_store
from dpconfig.adapters.console_log import console
from dpconfig.adapters.hid_common import get_duckypad_path, query_info
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_slots import visible_slots
from dpconfig.entrypoints.common import device_wiring
from dpconfig.service_layer import compile_service, connect_flow, save_flow, syntax_check
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import ConnectPorts, SavePorts


PROTOCOL = 1
SPIKE_DATA = Path(os.environ.get('DUCKYPAD_SPIKE_DATA') or user_data_dir('duckypad_f2_spike', 'msetsma', roaming=True))
SLOT_COUNT = 68
EDIT_COMMANDS = frozenset({'swap', 'set_script', 'select_profile', 'remove_profile'})
OPERATIONS = frozenset({'open_folder', 'save', 'fake_job', 'folder_loop', 'device_query', 'make_demo', 'log_flood'})
# What a command may raise and the page is told about; anything else is a spike bug and ends the flow thread.
COMMAND_ERRORS = (DuckypadError, OSError, ValueError, RuntimeError, KeyError, IndexError, TypeError)
PATH_QUESTIONS = frozenset({'askdirectory', 'askopenfilename'})

Msg = dict[str, Any]


def claim_stdout() -> TextIO:
    """Keep the real stdout for the protocol; send every other write to fd 1 or ``sys.stdout`` to stderr."""
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return os.fdopen(proto_fd, 'w', encoding='utf-8', newline='\n')


def _no_answer(kind: str) -> str | None:
    """What a missing UI answers: No, cancel, or no path."""
    return '' if kind in PATH_QUESTIONS else None


@dataclass  # gate: mutable: the reader thread sets value, then the event
class _Pending:
    kind: str
    event: threading.Event = field(default_factory=threading.Event)
    value: Any = None


class Core:
    def __init__(self, out: TextIO) -> None:
        self.out = out
        self.out_lock = threading.Lock()
        self.lock = threading.Lock()
        self.jobs: queue.Queue[tuple[Any, str, Msg] | None] = queue.Queue()
        self.pending: dict[int, _Pending] = {}
        self.ui_attached = False
        self.operation: str | None = None
        self.question_ids = itertools.count(1)
        self.version = 0
        self.transcript: list[list[str | None]] = []
        self.selected = 0
        self.slow_s = 0.0
        self.session = Session(
            device=DuckyPadDevice(),
            settings=dp_global_settings([], []),
            profiles=[],
            root_path='',
            skipped_on_load=SkippedOnLoad(),
        )

    # --- output ---------------------------------------------------------------

    def send(self, msg: Msg) -> None:
        line = json.dumps(msg)
        with self.out_lock:
            try:
                self.out.write(line + '\n')
                self.out.flush()
            except (OSError, ValueError):
                console.info('send failed: the shell is gone')  # stdin end of file ends the process

    def status(self, text: str) -> None:
        self.send({'type': 'status', 'text': text})

    def snapshot(self) -> Msg:
        s = self.session
        profiles = s.profiles
        sel = self.selected if 0 <= self.selected < len(profiles) else None
        keys = []
        if sel is not None:
            for slot, key in enumerate(profiles[sel].keylist[:SLOT_COUNT]):
                if key is not None:
                    keys.append({'slot': slot, 'name': key.name, 'script': key.script, 'color': key.color})
        self.version += 1
        return {
            'type': 'state',
            'version': self.version,
            'operation': self.operation,
            'unsaved': s.has_unsaved_changes(),
            'root': s.root_path,
            'device_type': s.device.device_type,
            'local_dir': s.device.connection_type == s.device.local_dir,
            'visible': sorted(visible_slots(s.device.device_type)),
            'profiles': [str(p.name) for p in profiles],
            'selected': sel,
            'keys': keys,
        }

    def push_state(self) -> None:
        self.send(self.snapshot())

    # --- questions --------------------------------------------------------------

    def ask(self, kind: str, title: str | None = None, message: str | None = None) -> Any:
        """Send a question and block the flow thread until the answer; No / cancel when no UI is there."""
        self.transcript.append([kind, title])
        with self.lock:
            if not self.ui_attached:
                console.info('question %s %r answered No: no UI', kind, title)
                return _no_answer(kind)
            qid = next(self.question_ids)
            slot = _Pending(kind)
            self.pending[qid] = slot
        self.send({'type': 'question', 'id': qid, 'kind': kind, 'title': title, 'message': message})
        slot.event.wait()
        return slot.value

    def answer(self, qid: int, value: Any) -> None:
        with self.lock:
            slot = self.pending.pop(qid, None)
        if slot is not None:
            slot.value = value
            slot.event.set()

    def drop_ui(self, reason: str) -> None:
        """The page is gone: answer every pending question No / cancel, and every later one until a new hello."""
        with self.lock:
            self.ui_attached = False
            pending, self.pending = self.pending, {}
        for slot in pending.values():
            slot.value = _no_answer(slot.kind)
            slot.event.set()
        if pending:
            console.info('%s: answered %d pending question(s) No', reason, len(pending))

    # --- input ------------------------------------------------------------------

    def handle(self, msg: Msg) -> None:
        kind = msg.get('type')
        if kind == 'hello':
            with self.lock:
                self.ui_attached = True
            frozen = bool(getattr(sys, 'frozen', False))
            self.send({'type': 'hello', 'protocol': PROTOCOL, 'pid': os.getpid(), 'frozen': frozen})
            self.push_state()
        elif kind == 'ui_gone':
            self.drop_ui('ui_gone')
        elif kind == 'answer':
            self.answer(msg.get('id', -1), msg.get('value'))
        elif kind == 'close_request':
            with self.lock:
                busy = self.operation
            verdict = 'refused' if busy else ('ask' if self.session.has_unsaved_changes() else 'ok')
            self.send({'type': 'close_reply', 'verdict': verdict, 'operation': busy})
        elif kind == 'cmd':
            self.command(msg)
        else:
            console.info('unknown message %r', msg)

    def command(self, msg: Msg) -> None:
        cid, name, args = msg.get('id'), str(msg.get('name')), msg.get('args') or {}
        if name == 'check_script':  # read-only and short: answered here, never queued behind an operation
            self.send({'type': 'reply', 'id': cid, 'ok': True, 'result': self.check_script(args.get('text', ''))})
            return
        with self.lock:
            refused = self.operation if self.operation is not None and name in EDIT_COMMANDS | OPERATIONS else None
            if refused is None and name in OPERATIONS:
                self.operation = name
        if refused:
            self.send({'type': 'reply', 'id': cid, 'ok': False, 'error': f'refused: {refused} is running'})
            return
        if name in OPERATIONS:
            self.push_state()
        self.jobs.put((cid, name, args))

    # --- flow thread ------------------------------------------------------------

    def flow_loop(self) -> None:
        while (job := self.jobs.get()) is not None:
            cid, name, args = job
            self.transcript = []
            started = time.monotonic()
            try:
                result = self.handlers()[name](**args)
                reply = {'type': 'reply', 'id': cid, 'ok': True, 'result': result}
            except COMMAND_ERRORS as e:
                console.exception('%s failed', name)  # logging drops an OSError of a dead stderr
                reply = {'type': 'reply', 'id': cid, 'ok': False, 'error': f'{type(e).__name__}: {e}'}
            finally:
                with self.lock:
                    was_op = self.operation == name
                    if was_op:
                        self.operation = None
            if was_op:
                seconds = round(time.monotonic() - started, 3)
                self.send({'type': 'op_done', 'name': name, 'seconds': seconds, 'questions': self.transcript})
            self.send(reply)
            self.push_state()

    def handlers(self) -> dict[str, Any]:
        return {
            'select_profile': self.do_select_profile,
            'swap': self.do_swap,
            'set_script': self.do_set_script,
            'remove_profile': self.do_remove_profile,
            'open_folder': self.do_open_folder,
            'save': self.do_save,
            'fake_job': self.do_fake_job,
            'folder_loop': self.do_folder_loop,
            'device_query': self.do_device_query,
            'make_demo': self.do_make_demo,
            'log_flood': self.do_log_flood,
        }

    # --- commands: edits --------------------------------------------------------

    def _profile(self) -> dp_profile:
        if not 0 <= self.selected < len(self.session.profiles):
            raise ValueError('no profile selected')
        return self.session.profiles[self.selected]

    def do_select_profile(self, index: int) -> None:
        if not 0 <= index < len(self.session.profiles):
            raise ValueError(f'no profile {index}')
        self.selected = index

    def do_swap(self, a: int, b: int) -> Msg:
        """Swap two slots of the selected profile, as ``key_grid_flow.release_drag`` does, then renumber."""
        if not (0 <= a < SLOT_COUNT and 0 <= b < SLOT_COUNT) or a == b:
            raise ValueError(f'bad swap {a} {b}')
        keylist = self._profile().keylist
        keylist[a], keylist[b] = keylist[b], keylist[a]
        for slot, key in enumerate(keylist):
            if key is not None:
                key.index = slot + 1
        return {'a': a, 'b': b}

    def do_set_script(self, slot: int, text: str) -> None:
        """Store the press script of a key, as ``script_editor_flow.store_edit`` does (leading blanks dropped)."""
        key = self._profile().keylist[slot]
        if key is None:
            raise ValueError(f'slot {slot} is empty')
        key.script = text.lstrip(' \t')

    def do_remove_profile(self, index: int) -> None:
        del self.session.profiles[index]
        self.selected = min(self.selected, len(self.session.profiles) - 1)

    def check_script(self, text: str) -> Msg:
        """The real compiler's syntax check, as ``script_editor_flow.check_syntax`` runs it."""
        import_dict = compile_service.build_import_dict(self.session.settings)
        result = syntax_check.check_listing(text.split('\n'), import_dict)
        report = syntax_check.syntax_report(result, 'Edit Headers')
        return {'ok': report.is_ok, 'text': report.text, 'line': report.highlight_line}

    # --- commands: operations ---------------------------------------------------

    def do_open_folder(self, path: str | None = None) -> Msg:
        """Local-folder mode: ``connect_flow.select_root_folder`` with its folder and model questions sent to the UI."""
        s = self.session
        s.device = DuckyPadDevice()
        s.device.connection_type = s.device.local_dir
        ui = device_wiring.ConnectUi(
            pick=_never,
            fw_compatible=_never,
            msc_drive=_never,
            progress=self._progress,
            open_mac_linux_instruction=_never,
            has_unsaved_changes=s.has_unsaved_changes,
        )
        ports = ConnectPorts(
            dialogs=BridgeDialogs(self),
            status=BridgeStatus(self),
            grid=BridgeGrid(self),
            deps=device_wiring.connect_deps(ui),
            grid_errors=(IndexError,),
        )
        loaded = connect_flow.select_root_folder(s, ports, path)
        self.selected = 0
        return {'loaded': loaded, 'root': s.root_path, 'profiles': len(s.profiles)}

    def do_save(self, slow_ms: int = 0) -> Msg:
        """The real ``save_flow.save_click`` into the local folder; ``slow_ms`` waits after each key and each file."""
        s = self.session
        if s.device.connection_type != s.device.local_dir or not s.root_path:
            raise RuntimeError('the spike saves to a local folder only; open one first')
        self.slow_s = slow_ms / 1000
        ui = device_wiring.SaveUi(msc_drive=_never, progress=self._progress, pump=self._pump)
        deps = replace(
            device_wiring.save_deps(ui, AppConfig.from_env(os.environ)),
            backup_path=str(SPIKE_DATA / 'profile_backups'),
            temp_dir_path=str(SPIKE_DATA / 'temp_dir'),
        )
        ports = SavePorts(dialogs=BridgeDialogs(self), status=BridgeStatus(self), grid=BridgeGrid(self), deps=deps)
        save_flow.save_click(s, ports)
        return {'unsaved': s.has_unsaved_changes(), 'root': s.root_path}

    def _pump(self) -> None:
        self.send({'type': 'progress', 'text': 'compiled a key'})
        if self.slow_s:
            time.sleep(self.slow_s)

    def _progress(self, text: str) -> None:
        self.send({'type': 'progress', 'text': text})
        if self.slow_s:
            time.sleep(self.slow_s)

    def do_fake_job(self, seconds: int = 10) -> None:
        for i in range(seconds):
            self.status(f'fake job {i + 1}/{seconds} s')
            time.sleep(1)

    def do_folder_loop(self, count: int = 50) -> Msg:
        """Check S5: ask for a folder ``count`` times; counts the answers that are a path."""
        paths = 0
        times = []
        for i in range(count):
            self.status(f'folder dialog {i + 1}/{count}')
            started = time.monotonic()
            answer = BridgeDialogs(self).askdirectory()
            times.append(round(time.monotonic() - started, 3))
            paths += bool(answer)
            if not self.ui_attached:
                break
        return {'asked': len(times), 'paths': paths, 'seconds': times}

    def do_device_query(self, rounds: int = 20) -> Msg:
        """Check S9, read-only: enumerate and send the info query (opcode 0) ``rounds`` times. Nothing else."""
        results: dict[str, Msg] = {}
        for i in range(rounds):
            self.status(f'device query {i + 1}/{rounds}')
            for path in get_duckypad_path():
                entry = results.setdefault(repr(path), {'ok': 0, 'bad': 0, 'errors': [], 'replies': []})
                _query_once(path, entry)
        return {'rounds': rounds, 'devices': results}

    def do_make_demo(self, path: str | None = None) -> Msg:
        """Write a small Pro profile tree (keys on the grid, an encoder and an expansion channel) into a new subfolder."""
        if path is None:
            path = BridgeDialogs(self).askdirectory()
        if not path:
            return {'written': None}
        target = Path(path) / time.strftime('spike_demo_%Y%m%d_%H%M%S')
        write_demo_tree(str(target))
        return {'written': str(target)}

    def do_log_flood(self, lines: int = 500) -> Msg:
        """Check S10: write log lines every way the core can while protocol lines go out; the page counts both."""
        for i in range(lines):
            console.info('console_log line %d', i)
            sys.stdout.write(f'sys.stdout line {i}\n')
            os.write(1, f'raw fd1 line {i}\n'.encode())
            sys.stderr.write(f'stderr line {i}\n')
            self.send({'type': 'tick', 'n': i})
        return {'lines': lines}


def _query_once(path: bytes, entry: Msg) -> None:
    try:
        msg = query_info(path)
    except (DuckypadError, OSError, ValueError) as e:
        entry['bad'] += 1
        entry['errors'].append(f'{type(e).__name__}: {e}')
        return
    if msg[2] != 0:
        entry['bad'] += 1
        entry['errors'].append(f'status byte {msg[2]}')
        return
    entry['ok'] += 1
    serial = int.from_bytes(bytes(msg[7:11]), 'big')
    reply = {'fw': f'{msg[3]}.{msg[4]}.{msg[5]}', 'model': msg[6], 'serial': f'{serial:08X}'}
    if reply not in entry['replies']:
        entry['replies'].append(reply)


def _never(*args: object) -> Any:
    raise RuntimeError(f'the spike never calls this (local folder only): {args!r}')


class BridgeDialogs:
    """``ui_ports.SaveDialogs`` over the protocol: each call is a question; a missing UI answers No / cancel."""

    def __init__(self, core: Core) -> None:
        self.core = core

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        return bool(self.core.ask('askyesno', title, message))

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        return bool(self.core.ask('askokcancel', title, message))

    def askyesno_warning(self, title: str, message: str) -> bool:
        return bool(self.core.ask('askyesno_warning', title, message))

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self.core.ask('showinfo', title, message)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self.core.ask('showerror', title, message)

    def showwarning(self, title: str | None = None, message: str | None = None) -> None:
        self.core.ask('showwarning', title, message)

    def askdirectory(self) -> str:
        return self.core.ask('askdirectory') or ''

    def askopenfilename(self, title: str) -> str:
        return self.core.ask('askopenfilename', title) or ''


class BridgeStatus:
    def __init__(self, core: Core) -> None:
        self.core = core
        self.text = ''

    def set(self, text: str, /) -> None:
        self.text = text
        self.core.status(text)

    def get(self) -> str:
        return self.text

    def update(self) -> None:
        return


class BridgeGrid:
    def __init__(self, core: Core) -> None:
        self.core = core

    def update_profile_display(self) -> None:
        self.core.push_state()

    def ui_reset(self) -> None:
        return

    def enable_buttons(self) -> None:
        return

    def show_relf(self) -> None:
        return

    def hide_relf(self) -> None:
        return

    def select_first_profile(self) -> None:
        self.core.selected = 0


DEMO_KEYS = {
    0: 'STRING one',
    1: 'STRING two',
    2: 'STRING three',
    7: 'STRING eight',
    19: 'ENTER',
    20: 'MK_VOLUP',
    21: 'MK_VOLDOWN',
    36: 'STRING exp one',
    37: 'STRING exp two',
}


def write_demo_tree(target: str, profile_names: Sequence[str] = ('Spike1', 'Spike2', 'Spike3')) -> None:
    """A compiled Pro tree written by the real ``profile_store.write_profile_tree``."""
    settings = dp_global_settings([], [])
    profiles = []
    for name in profile_names:
        profile = dp_profile()
        profile.name = name
        for slot, script in DEMO_KEYS.items():
            key = dp_key()
            key.name = f'k{slot}'
            key.index = slot + 1
            key.script = script
            profile.keylist[slot] = key
        profiles.append(profile)
    device = DuckyPadDevice()
    compile_service.compile_all_scripts(profiles, settings, device_type=device.dp24)
    target_spec = SaveTarget(save_path=target, device_type=device.dp24)
    profile_store.write_profile_tree(profiles, settings, target_spec, SaveHooks())


def main() -> None:
    core = Core(claim_stdout())
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding='utf-8')
    sys.stderr = sys.stdout = io.TextIOWrapper(
        sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True
    )
    flow = threading.Thread(target=core.flow_loop, name='flow')
    flow.start()
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            console.info('bad input line %r', line[:200])
            continue
        core.handle(msg)
    # End of file: the shell is gone. Answer No to what is pending, finish the running command, exit.
    core.drop_ui('stdin closed')
    core.jobs.put(None)
    flow.join()
    console.info('core exits')


if __name__ == '__main__':
    main()
