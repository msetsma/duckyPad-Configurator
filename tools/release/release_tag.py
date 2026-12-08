"""Which app a release tag builds (F2 phase 6.1, docs/build-and-release.md §8).

Both apps release from one tag scheme, ``v<version>``, and the version tells them apart: the Tk app is
``4.1.x`` (``THIS_VERSION_NUMBER`` in ``src/duckypad_config.py``) and the new app ``5.0.0-alpha.N`` and later
(``version`` in ``app/package.json``), owner decision D11. A tag that equals neither is refused.

``UNRELEASED_APP_VERSION`` marks a new app that has had no release yet; it is never released. Once
``app/package.json`` holds another version, the first new-app release is under way and Tk tags are refused
(D12: the first new-app release ends Tk builds).

Run from the repo root with ``src`` on the path, as release.yml does::

    PYTHONPATH=src python3 tools/release/release_tag.py v5.0.0-alpha.1 >> "$GITHUB_OUTPUT"

It writes ``product=tk`` or ``product=app`` and ``version=<version>``, or exits with status 1 and a message.
"""

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from _zip_source import read_version


__all__ = ['UNRELEASED_APP_VERSION', 'Product', 'Release', 'TagError', 'Versions', 'classify', 'read_versions']

APP_PACKAGE = Path('app') / 'package.json'
TK_MAIN = Path('src') / 'duckypad_config.py'
UNRELEASED_APP_VERSION = '5.0.0-alpha.0'


class Product(StrEnum):
    """The app a tag builds: the Tk app (``frozen-build.yml``) or the new app (``app-package.yml``)."""

    TK = 'tk'
    APP = 'app'


class TagError(ValueError):
    """The tag builds no app, or the app it names may not be released now."""


@dataclass(frozen=True)
class Versions:
    """The two version sources: ``THIS_VERSION_NUMBER`` of the Tk app and ``version`` of ``app/package.json``."""

    tk: str
    app: str


@dataclass(frozen=True)
class Release:
    """What a tag builds."""

    product: Product
    version: str


def read_versions(root: Path) -> Versions:
    """Both versions from the files under the repo root ``root``."""
    tk = read_version(root.joinpath(TK_MAIN).read_text(encoding='utf-8'))
    if tk is None:
        message = f'no THIS_VERSION_NUMBER line in {TK_MAIN}'
        raise TagError(message)
    app = json.loads(root.joinpath(APP_PACKAGE).read_text(encoding='utf-8'))['version']
    return Versions(tk=tk, app=app)


def classify(tag: str, versions: Versions) -> Release:
    """The release ``tag`` builds; raises ``TagError`` for a tag that builds nothing."""
    if tag == f'v{versions.app}':
        if versions.app == UNRELEASED_APP_VERSION:
            message = f'{versions.app} is the new app before its first release; set the release version first'
            raise TagError(message)
        return Release(Product.APP, versions.app)
    if tag == f'v{versions.tk}':
        if versions.app != UNRELEASED_APP_VERSION:
            message = f'Tk builds ended with the first new-app release (D12); app/package.json is {versions.app}'
            raise TagError(message)
        return Release(Product.TK, versions.tk)
    message = f'tag {tag} matches neither the Tk app (v{versions.tk}) nor the new app (v{versions.app})'
    raise TagError(message)


def main(argv: Sequence[str]) -> int:
    """Classify the tag in ``argv[1]`` against the working directory's files."""
    if len(argv) != 2:
        sys.stderr.write('usage: release_tag.py <tag>\n')
        return 2
    try:
        release = classify(argv[1], read_versions(Path.cwd()))
    except TagError as error:
        sys.stderr.write(f'{error}\n')
        return 1
    sys.stdout.write(f'product={release.product}\nversion={release.version}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
