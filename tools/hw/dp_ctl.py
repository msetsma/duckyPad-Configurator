"""Spike: drive a plugged-in duckyPad over HID from the command line.

Uses the firmware's runtime opcodes (docs/device-protocol.md §4.1) through the app's own
frame builder and busy-retry (``hid_transport``). No file, dump or SD command is sent.

    uv run python tools/hw/dp_ctl.py info
    uv run python tools/hw/dp_ctl.py goto <name|number>     # number = 1-based, as in profile_info.txt
    uv run python tools/hw/dp_ctl.py next | prev | sleep | wake
    uv run python tools/hw/dp_ctl.py led <0-19> <r> <g> <b>  # Pro only; lost at the next redraw
    uv run python tools/hw/dp_ctl.py reboot [--msc]          # --msc: come back as a USB drive

``--model pro|2020`` picks one when both are plugged in (default: the first found).

Every command holds the one-core lock (``core.lock`` in the app-data folder, the lock ``push``,
``flash`` and the new app's core take) from the scan to its last device call, so ``reboot --msc``
never cuts into a running Save, push or flash. While another session holds it, the command
refuses before it opens the pad.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

import hid

from dpconfig.adapters import hid_common, hid_open, hid_transport
from dpconfig.adapters.shared import app_save_path
from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.entrypoints.common.flash_device import core_lock
from dpconfig.service_layer.flash import HeldLock, one_core_lock


GOTO_NUMBER, PREV, NEXT, SET_LED = 1, 2, 3, 4
SLEEP, WAKE, GOTO_NAME = 21, 22, 23
MODEL_BYTE = {'2020': 20, 'pro': 24}


def pick(model: str | None) -> dict:
    found = hid_common.scan_duckypads() or []
    if model:
        found = [d for d in found if d['dp_model'] == MODEL_BYTE[model]]
    if not found:
        sys.exit('no duckyPad found')
    return found[0]


def send(dp: dict, opcode: int, payload: Sequence[int] = (), expect_reply: bool = True) -> list[int] | None:
    dev = hid.device()
    hid_open.open_path(dev, dp['hid_path'])
    try:
        frame = hid_transport.make_frame(opcode, list(payload))
        if not expect_reply:
            dev.write(frame)
            return None
        return hid_transport.request(dev, frame, f'opcode {opcode}')
    finally:
        dev.close()


def show_info(dp: dict) -> None:
    msg = dp['hid_msg']
    model = {20: 'duckyPad 2020', 24: 'duckyPad Pro'}.get(msg[6], f'model {msg[6]}')
    out(f'{model}  fw {dp["fw_version"]}  serial {dp["serial"]}  profile #{msg[11]}  sleeping={msg[12]}')


SIMPLE = {'next': NEXT, 'prev': PREV, 'sleep': SLEEP, 'wake': WAKE}


def out(text: str) -> None:
    sys.stdout.write(text + '\n')


def parse(argv: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', choices=MODEL_BYTE)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('info')
    sub.add_parser('goto').add_argument('target')
    for name in SIMPLE:
        sub.add_parser(name)
    led = sub.add_parser('led')
    for name in ('index', 'r', 'g', 'b'):
        led.add_argument(name, type=int)
    sub.add_parser('reboot').add_argument('--msc', action='store_true')
    return ap.parse_args(argv)


class LockRefusedError(DuckypadError):
    """Another Configurator session holds the one-core lock."""


def main(argv: Sequence[str] | None = None, lock_of: Callable[[], HeldLock] | None = None) -> None:
    args = parse(argv)
    try:
        with one_core_lock(lock_of or core_lock(Path(app_save_path)), LockRefusedError):
            run(args)
    except LockRefusedError as e:
        raise SystemExit(f'dp_ctl: refused: {e}') from e


def run(args: argparse.Namespace) -> None:
    dp = pick(args.model)
    if args.cmd == 'reboot':
        send(dp, hid_transport.HID_COMMAND_SW_RESET, [1] if args.msc else [], expect_reply=False)
        out('reset sent; wait ~5 s')
        return
    if args.cmd in SIMPLE:
        send(dp, SIMPLE[args.cmd])
    elif args.cmd == 'goto' and args.target.isdigit():
        send(dp, GOTO_NUMBER, [int(args.target)])
    elif args.cmd == 'goto':
        send(dp, GOTO_NAME, list(args.target.encode('utf-8')))
    elif args.cmd == 'led':
        send(dp, SET_LED, [args.index, args.r, args.g, args.b])
    show_info(pick(args.model) if args.cmd != 'info' else dp)


if __name__ == '__main__':
    main()
