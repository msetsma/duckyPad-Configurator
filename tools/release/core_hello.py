"""Smoke check of a built core (F2 phase 6.1): send ``hello`` and expect the accepted reply and a state.

app-package.yml runs it on the frozen core and again on the copy inside each package, so a release never
ships a core that cannot start. The core gets only ``hello``, then the end of its input, so it exits by itself.

Run from the repo root with ``src`` on the path and the locked environment::

    PYTHONPATH=src uv run --locked --no-dev python tools/release/core_hello.py --frozen <core executable>

``--frozen`` also requires the reply to say the core is a frozen build. Exits with status 1 and a message
when the check fails.
"""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dpconfig.entrypoints.core_process.protocol import PROTOCOL


__all__ = ['HandshakeError', 'check']

TIMEOUT_S = 120


class HandshakeError(RuntimeError):
    """The core did not answer ``hello`` as a working core does."""


def _messages(stdout: str) -> list[dict[str, Any]]:
    try:
        return [json.loads(line) for line in stdout.splitlines() if line.strip()]
    except json.JSONDecodeError as error:
        message = f'the core wrote a line that is not JSON: {error}'
        raise HandshakeError(message) from error


def check(command: Sequence[str], *, frozen: bool) -> None:
    """Run ``command`` as a core, send ``hello``; raises ``HandshakeError`` unless it is accepted and a state follows.

    The core runs without ``PYTHONPATH``, so it can only import what it carries: a frozen core its bundle,
    a source core the folder of its entry file.
    """
    hello = json.dumps({'type': 'hello', 'protocol': PROTOCOL}) + '\n'
    env = {name: value for name, value in os.environ.items() if name != 'PYTHONPATH'}
    done = subprocess.run(
        list(command),
        input=hello,
        env=env,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=TIMEOUT_S,
        check=False,
    )
    if done.returncode != 0:
        message = f'the core exited with {done.returncode}:\n{done.stderr}'
        raise HandshakeError(message)
    messages = _messages(done.stdout)
    replies = [m for m in messages if m.get('type') == 'hello']
    if not replies or not replies[0].get('accepted'):
        message = f'no accepted hello reply in {messages}'
        raise HandshakeError(message)
    if frozen and not replies[0].get('frozen'):
        message = f'the core is not a frozen build: {replies[0]}'
        raise HandshakeError(message)
    if not any(m.get('type') == 'state' for m in messages):
        message = f'the core sent no state after hello: {messages}'
        raise HandshakeError(message)


def main(argv: Sequence[str]) -> int:
    """Check the core named on the command line."""
    parser = argparse.ArgumentParser(description='Send hello to a built core and check its answer.')
    parser.add_argument('--frozen', action='store_true', help='also require a frozen build')
    parser.add_argument('core', nargs='+', help='the core executable and its arguments')
    args = parser.parse_args(argv)
    program = Path(args.core[0])
    command = [str(program.absolute()) if program.is_file() else args.core[0], *args.core[1:]]
    try:
        check(command, frozen=args.frozen)
    except (HandshakeError, OSError, subprocess.TimeoutExpired) as error:
        sys.stderr.write(f'core check failed: {error}\n')
        return 1
    sys.stdout.write(f'core check passed: {" ".join(args.core)}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
