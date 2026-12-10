"""``python -m dpconfig.entrypoints.cli push <folder>``: Save a local profile folder to a duckyPad without a window (F13).

``flash`` puts a firmware file on a duckyPad (F17, docs/firmware-update.md); same exit codes.

Exit codes: 0 after "Done!", 1 when the push stopped (a refused question, an error, nothing
found to push to), 2 for a bad command line (argparse) or a request that cannot start.
Rules and examples: docs/hid-dev-loop.md section 3.2.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.adapters.shared import app_save_path, backup_path, ensure_dir
from dpconfig.entrypoints.cli import flash_command
from dpconfig.entrypoints.cli.push import MODELS, PushAdapters, PushError, PushOutcome, PushRequest, push
from dpconfig.entrypoints.common import app_bootstrap, flash_device, log_setup
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.flash import FlashAdapters, FlashError, flash


__all__ = ['EXIT_BAD_REQUEST', 'EXIT_DONE', 'EXIT_STOPPED', 'main', 'operation_of', 'parse_request', 'run']

EXIT_DONE = 0
EXIT_STOPPED = 1
EXIT_BAD_REQUEST = 2
COMMANDS = ('push', 'flash')


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m dpconfig.entrypoints.cli')
    commands = parser.add_subparsers(dest='command', required=True)
    push_cmd = commands.add_parser('push', help="Save a local profile folder to a duckyPad, as the app's Save does")
    push_cmd.add_argument('folder', help='the profile folder (profile_info.txt and the profile folders)')
    push_cmd.add_argument('--yes', action='store_true', help='answer Yes to every question that guards data')
    push_cmd.add_argument('--profile', help='the profile the duckyPad shows after the reboot (exact name)')
    push_cmd.add_argument('--serial', help='the duckyPad with this serial number')
    push_cmd.add_argument(
        '--model', choices=MODELS, help='the duckyPad of this model; the target model with --to-folder'
    )
    push_cmd.add_argument('--folder-model', choices=MODELS, help="the folder's layout (default: the target's model)")
    push_cmd.add_argument('--to-folder', help='push to this local folder (such as an SD card) instead of a duckyPad')
    push_cmd.add_argument(
        '--allow-skipped',
        action='store_true',
        help='push a folder whose load left keys, profiles or lines out; their files stay on the duckyPad',
    )
    flash_command.add_parser(commands)
    return parser


def parse_request(argv: Sequence[str]) -> PushRequest:
    """The push the command line asks for; argparse exits with code 2 on a bad one."""
    args = _parser().parse_args(argv)
    return PushRequest(
        folder=args.folder,
        yes=args.yes,
        profile=args.profile,
        serial=args.serial,
        model=args.model,
        folder_model=args.folder_model,
        to_folder=args.to_folder,
        allow_skipped=args.allow_skipped,
    )


def _report(outcome: PushOutcome) -> int:
    if outcome.ok:
        console.info('push: done')
        return EXIT_DONE
    if outcome.refused:
        console.error('push stopped at: %s (run again with --yes to accept)', '; '.join(outcome.refused))
    else:
        console.error('push stopped: %s', outcome.status or 'nothing was written')
    return EXIT_STOPPED


def _run_flash(args: argparse.Namespace, adapters: FlashAdapters | None) -> int:
    if adapters is None:
        console.error('flash: no adapters were given to this run')
        return EXIT_BAD_REQUEST
    try:
        outcome = flash(flash_command.request_of(args), adapters)
    except FlashError as e:
        console.error('flash: %s', e)
        return EXIT_BAD_REQUEST
    return EXIT_DONE if outcome.ok else EXIT_STOPPED


def run(argv: Sequence[str], adapters: PushAdapters, flash_adapters: FlashAdapters | None = None) -> int:
    """Parse ``argv``, push or flash with the adapters, log the result; the exit code."""
    args = _parser().parse_args(argv)
    if args.command == 'flash':
        return _run_flash(args, flash_adapters)
    request = parse_request(argv)
    try:
        outcome = push(request, adapters)
    except PushError as e:
        console.error('push: %s', e)
        return EXIT_BAD_REQUEST
    return _report(outcome)


def operation_of(argv: Sequence[str]) -> str | None:
    """The command a log line names as its operation; None for a command line argparse will refuse."""
    return argv[0] if argv and argv[0] in COMMANDS else None


def main() -> None:
    """The command line over the app's own adapters and app-data folders.

    F16: the log lines (Save's step times among them) go to stderr and ``<app data>/logs/cli.log``;
    the console stays the command's own output on stdout.
    """
    operation = operation_of(sys.argv[1:])
    log_setup.configure(log_setup.CLI, os.environ).follow(lambda: operation)
    app_bootstrap.configure_process()
    ensure_dir(app_save_path)
    ensure_dir(backup_path)
    config = AppConfig.from_env(os.environ)
    lock = flash_device.core_lock(Path(app_save_path))
    sys.exit(run(sys.argv[1:], PushAdapters.real(config, lock), flash_device.real_adapters(config, lock)))


if __name__ == '__main__':
    main()
