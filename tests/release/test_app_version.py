"""The new app's version has one source, ``version`` in ``app/package.json``; every copy must agree (F2 phase 6.1).

The copies: ``app/src-tauri/Cargo.toml`` and its ``Cargo.lock`` entry repeat it, ``tauri.conf.json`` reads it
from ``package.json`` and no overlay config overrides it, the shell passes its own version to the core as
``--app-version``, and the release workflow accepts the tag ``v<version>`` through ``release_tag.read_versions``.
"""

import json
import re
from pathlib import Path
from typing import Any

import tomllib
from release_tag import Versions, read_versions
from src_paths import REPO

from dpconfig.domain.version_order import version_key


APP = REPO / 'app'
TAURI = APP / 'src-tauri'
SHELL_CRATE = 'duckypad-configurator'
APP_VERSION_ARG = re.compile(r'"--app-version",\s*([^\]]+?)\s*\]')
SHELL_OWN_VERSION = '&app.package_info().version.to_string()'


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding='utf-8'))


def _package_version() -> str:
    return _json(APP / 'package.json')['version']


def test_cargo_toml_repeats_the_package_version() -> None:
    cargo = tomllib.loads((TAURI / 'Cargo.toml').read_text(encoding='utf-8'))
    assert cargo['package']['version'] == _package_version()


def test_cargo_lock_holds_the_package_version() -> None:
    lock = tomllib.loads((TAURI / 'Cargo.lock').read_text(encoding='utf-8'))
    versions = [p['version'] for p in lock['package'] if p['name'] == SHELL_CRATE]
    assert versions == [_package_version()]


def test_tauri_conf_reads_the_version_from_package_json() -> None:
    assert _json(TAURI / 'tauri.conf.json')['version'] == '../package.json'


def test_no_overlay_config_overrides_the_version() -> None:
    overlays = [path for path in TAURI.glob('*.conf.json') if path.name != 'tauri.conf.json']
    assert overlays, 'expected the overlay configs of the test and release builds'
    assert [path.name for path in overlays if 'version' in _json(path)] == []


def test_the_shell_passes_its_own_version_to_the_core() -> None:
    """Both ways the shell starts the core (source run and bundled core) pass ``package_info().version``."""
    source = (TAURI / 'src' / 'lib.rs').read_text(encoding='utf-8')
    passed = APP_VERSION_ARG.findall(source)
    assert passed == [SHELL_OWN_VERSION, SHELL_OWN_VERSION]


def test_the_release_workflow_reads_the_same_versions() -> None:
    versions = read_versions(REPO)
    assert versions.app == _package_version()
    workflow = (REPO / '.github' / 'workflows' / 'release.yml').read_text(encoding='utf-8')
    assert 'tools/release/release_tag.py' in workflow


def test_the_new_app_is_numbered_above_the_tk_app() -> None:
    """D11: the new app is 5.x and the Tk app 4.1.x, so the update check of either sees the new app as newer."""
    versions: Versions = read_versions(REPO)
    assert versions.app.startswith('5.')
    assert version_key(versions.app) > version_key(versions.tk)
