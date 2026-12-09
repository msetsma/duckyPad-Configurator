"""The ``flash`` command line (F17): its options and the ``FlashRequest`` they make; docs/firmware-update.md."""

import argparse

from dpconfig.entrypoints.cli.flash import MODELS, FlashRequest


__all__ = ['add_parser', 'request_of']


def add_parser(commands: 'argparse._SubParsersAction[argparse.ArgumentParser]') -> None:
    """Add ``flash`` to the CLI's commands."""
    cmd = commands.add_parser(
        'flash', help='put a firmware file on a duckyPad Pro (a 2020: check the file and print the DFU steps)'
    )
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument('--file', help='a local firmware file, such as a fork build (asks first; --yes accepts)')
    source.add_argument('--latest', action='store_true', help="download upstream's newest official firmware")
    cmd.add_argument('--model', choices=MODELS, help='the duckyPad of this model')
    cmd.add_argument('--serial', help='the duckyPad with this serial number')
    cmd.add_argument('--to-card', help='copy the file to this folder (a Pro SD card in a card reader) instead')
    cmd.add_argument('--yes', action='store_true', help='answer Yes to every question that guards the duckyPad')
    cmd.add_argument('--dry-run', action='store_true', help='run every check and print the plan; write nothing')


def request_of(args: argparse.Namespace) -> FlashRequest:
    """The flash the parsed command line asks for."""
    return FlashRequest(
        file=args.file,
        latest=args.latest,
        model=args.model,
        serial=args.serial,
        to_card=args.to_card,
        yes=args.yes,
        dry_run=args.dry_run,
    )
