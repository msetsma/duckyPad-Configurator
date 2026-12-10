"""Hardware probe for F2 phase 5 tests 5.1 (macOS) and 5.2 (Linux): the info query, N times.

Read-only. It enumerates the duckyPads and sends the info query (opcode 0, the
frame ``hid_common.query_info`` sends) to each HID path, then counts the valid
firmware replies. It never sends a reset, RTC, file, dump or mass-storage command.

macOS runs two open modes, exclusive (today's way: hidapi seizes the device) and
non-exclusive; Linux and Windows run one (the default open). Run it from the
repo root, as the user and the way the test names (``sudo`` or not):

    uv run python tools/hw/info_probe.py [--tries 20] [--mode both|exclusive|non-exclusive] [--log FILE]

``--log FILE`` appends the output to FILE as well, for a frozen ``.app`` that has no console.

The probe holds the one-core lock (``core.lock`` in the app-data folder, the lock ``push``,
``flash`` and the new app's core take) for its whole run, so it never opens a pad during a
Save, push or flash. While another session holds it, the probe refuses before the scan.

Exit code 0 when every row passes, 1 when a row fails, 2 when no duckyPad is found,
3 when another Configurator session holds the one-core lock.
"""

import argparse
import ctypes
import os
import re
import sys
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

import hid

from dpconfig.adapters import hid_common, hid_transport
from dpconfig.adapters.shared import app_save_path
from dpconfig.domain.domain_errors import DeviceError, DuckypadError
from dpconfig.entrypoints.common.flash_device import core_lock
from dpconfig.service_layer.flash import HeldLock, one_core_lock


__all__ = ['build_query', 'check_reply', 'probe_path']

VENDOR_ID = 0x0483
PAD_NAMES = {hid_common.dp20_pid: '2020', hid_common.dpp_pid: 'Pro'}
STATUS_NAMES = {1: 'error', 2: 'busy', 3: 'eof'}
KNOWN_MODELS = {20, 24}  # dp_model byte of the reply: 2020, Pro (same set as tests/device/test_hardware_readonly)
READ_TIMEOUT_MS = 3000
EXIT_LOCKED = 3
IS_MAC = sys.platform == 'darwin'
_log_files: list[TextIO] = []  # the --log file while main() runs


def out(text: str) -> None:
    for stream in (sys.stdout, *_log_files):
        if stream is not None:  # a windowed frozen app may have no stdout
            stream.write(text + '\n')


def build_query() -> list[int]:
    """The app's info query, checked to be the all-zero opcode 0 frame."""
    frame = hid_common.get_empty_pc_to_duckypad_buf()
    if frame[2] != 0 or any(frame[1:2] + frame[3:]) or len(frame) != hid_transport.FRAME_SIZE:
        raise RuntimeError('the info query is not the all-zero opcode 0 frame; refusing to send it')
    return frame


def check_reply(reply: list[int]) -> str | None:
    """None for a valid firmware reply, else why not."""
    if len(reply) < 11:
        return f'short reply ({len(reply)} bytes)'
    if reply[2] != hid_common.HID_RESPONSE_OK:
        return f'status {reply[2]} ({STATUS_NAMES.get(reply[2], "unknown")})'
    info = hid_common.make_dp_info_dict(reply, b'')
    if info['dp_model'] not in KNOWN_MODELS or not re.fullmatch(r'\d+\.\d+\.\d+', info['fw_version']):
        return f'not a duckyPad reply (model {info["dp_model"]}, fw {info["fw_version"]})'
    return None


# hidapi's mac backend keeps one global open mode; hid_init() resets it to exclusive, so set it after the
# first enumerate and before each open. The Python wheel links hidapi statically and exports the symbols.
def _darwin_lib() -> ctypes.CDLL:
    lib = ctypes.CDLL(hid.__file__)
    lib.hid_darwin_set_open_exclusive.argtypes = [ctypes.c_int]
    lib.hid_darwin_set_open_exclusive.restype = None
    lib.hid_darwin_get_open_exclusive.argtypes = []
    lib.hid_darwin_get_open_exclusive.restype = ctypes.c_int
    return lib


def _set_exclusive(exclusive: bool) -> None:
    lib = _darwin_lib()
    lib.hid_darwin_set_open_exclusive(int(exclusive))
    if bool(lib.hid_darwin_get_open_exclusive()) != exclusive:
        raise RuntimeError('hidapi did not take the open mode')


def probe_path(
    path: bytes, tries: int, before_open: Callable[[], None] = lambda: None
) -> tuple[int, dict[str, int], str]:
    """Open, query, close ``tries`` times; returns (valid replies, failure reasons with counts, last valid firmware)."""
    valid = 0
    failures: dict[str, int] = {}
    firmware = '-'
    for _ in range(tries):
        reason = None
        try:
            before_open()
            dev = hid.device()
            dev.open_path(path)
            try:
                reply = hid_transport.exchange(
                    dev, build_query(), 'probing', hid_transport.Pacing(timeout_ms=READ_TIMEOUT_MS)
                )
            finally:
                dev.close()
            reason = check_reply(reply)
        except (OSError, RuntimeError, DeviceError) as e:  # a failed try is a row of the table, not a crash
            reason = f'{type(e).__name__}: {e}'.splitlines()[0]
        if reason is None:
            valid += 1
            firmware = hid_common.make_dp_info_dict(reply, path)['fw_version']
        else:
            failures[reason] = failures.get(reason, 0) + 1
    return valid, failures, firmware


@dataclass(frozen=True)
class Row:
    case: str
    pad: str
    valid: int
    tries: int
    failures: dict[str, int]
    firmware: str

    @property
    def passed(self) -> bool:
        return self.valid == self.tries


def _case_name(mode: str) -> str:
    who = 'sudo' if hasattr(os, 'geteuid') and os.geteuid() == 0 else 'normal user'
    return f'{who}, {mode} open' if IS_MAC else f'{who}, default open'


class LockRefusedError(DuckypadError):
    """Another Configurator session holds the one-core lock."""


def main(argv: Sequence[str] | None = None, lock_of: Callable[[], HeldLock] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--tries', type=int, default=20)
    parser.add_argument('--mode', choices=['both', 'exclusive', 'non-exclusive'], default='both', help='macOS only')
    parser.add_argument('--log', type=Path, help='append the output to this file as well')
    args = parser.parse_args(argv)
    lock = lock_of or core_lock(Path(app_save_path))
    if args.log is None:
        return _locked_run(args, lock)
    with args.log.open('a', encoding='utf-8', newline='\n') as log:
        _log_files.append(log)
        try:
            return _locked_run(args, lock)
        except Exception:  # a frozen .app has no console: put the traceback where the user looks
            log.write(traceback.format_exc())
            raise
        finally:
            _log_files.remove(log)


def _locked_run(args: argparse.Namespace, lock_of: Callable[[], HeldLock]) -> int:
    """``_run`` while this process holds the one-core lock; ``EXIT_LOCKED`` when another session holds it."""
    try:
        with one_core_lock(lock_of, LockRefusedError):
            return _run(args)
    except LockRefusedError as e:
        out(f'refused: {e}')
        return EXIT_LOCKED


def _run(args: argparse.Namespace) -> int:
    meta = {d['path']: d for d in hid.enumerate(VENDOR_ID)}  # also runs hid_init()
    paths = sorted(hid_common.get_duckypad_path())
    if not paths:
        out('No duckyPad found (VID 0483, PID d11c or d11d). Check the cable and the permissions.')
        return 2
    modes = [None]
    if IS_MAC:
        modes = ['exclusive', 'non-exclusive'] if args.mode == 'both' else [args.mode]

    rows = []
    for mode in modes:
        before = (lambda m=mode: _set_exclusive(m == 'exclusive')) if mode else (lambda: None)
        for path in paths:
            d = meta.get(path, {})
            pad = PAD_NAMES.get(d.get('product_id'), '?')
            where = f'iface {d.get("interface_number")}, usage {d.get("usage_page")}/{d.get("usage")}'
            valid, failures, firmware = probe_path(path, args.tries, before)
            rows.append(Row(_case_name(mode), f'{pad} ({where})', valid, args.tries, failures, firmware))

    out(f'platform {sys.platform}, hidapi {hid.__version__}, tries {args.tries}')
    width = max(len(r.case) for r in rows)
    for r in rows:
        out(
            f'{r.case:<{width}}  {r.pad:<34}  {r.valid:>2}/{r.tries}  {"PASS" if r.passed else "FAIL"}  fw {r.firmware}'
        )
        for reason, n in r.failures.items():
            out(f'{"":<{width}}    {n}x {reason}')
    return 0 if all(r.passed for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
