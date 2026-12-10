"""Check a release tag against the new app's version (F2 phase 6.1).

The app releases from the tag ``v<version>``, where ``version`` is the one in ``app/package.json`` (D11).
Any other tag is refused.

``UNRELEASED_APP_VERSION`` marks a new app that has had no release yet; it is never released.

Run from the repo root, as release.yml does::

    python3 tools/release/release_tag.py v5.0.0-alpha.1 >> "$GITHUB_OUTPUT"

It writes ``version=<version>``, or exits with status 1 and a message.
"""

import json
import sys
from collections.abc import Sequence
from pathlib import Path


__all__ = ['UNRELEASED_APP_VERSION', 'TagError', 'classify', 'read_app_version']

APP_PACKAGE = Path('app') / 'package.json'
UNRELEASED_APP_VERSION = '5.0.0-alpha.0'


class TagError(ValueError):
    """The tag names no releasable version of the app."""


def read_app_version(root: Path) -> str:
    """The ``version`` of ``app/package.json`` under the repo root ``root``."""
    return json.loads(root.joinpath(APP_PACKAGE).read_text(encoding='utf-8'))['version']


def classify(tag: str, app_version: str) -> str:
    """The version ``tag`` releases; raises ``TagError`` for a tag that releases nothing."""
    if tag != f'v{app_version}':
        message = f'tag {tag} does not match the app version (v{app_version})'
        raise TagError(message)
    if app_version == UNRELEASED_APP_VERSION:
        message = f'{app_version} is the new app before its first release; set the release version first'
        raise TagError(message)
    return app_version


def main(argv: Sequence[str]) -> int:
    """Check the tag in ``argv[1]`` against the working directory's files."""
    if len(argv) != 2:
        sys.stderr.write('usage: release_tag.py <tag>\n')
        return 2
    try:
        version = classify(argv[1], read_app_version(Path.cwd()))
    except TagError as error:
        sys.stderr.write(f'{error}\n')
        return 1
    sys.stdout.write(f'version={version}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
