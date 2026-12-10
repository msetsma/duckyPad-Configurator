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


EXACT_SEMVER = re.compile(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?')
CARGO_DEP_TABLES = ('dependencies', 'build-dependencies', 'dev-dependencies')
PAGE_DIALOG_PACKAGE = '@tauri-apps/plugin-dialog'


def _cargo_dep_version(spec: str | dict[str, Any]) -> str | None:
    """The version requirement of one Cargo dependency, or None for a path or git dependency."""
    if isinstance(spec, str):
        return spec
    if 'path' in spec or 'git' in spec:
        return None
    return spec.get('version', '')


def test_app_dependency_versions_are_exact() -> None:
    """Every npm and Cargo dependency of the app is pinned to one version, so a build never picks up a new release."""
    package = _json(APP / 'package.json')
    npm = {**package.get('dependencies', {}), **package.get('devDependencies', {})}
    assert npm
    assert {name: value for name, value in npm.items() if not EXACT_SEMVER.fullmatch(value)} == {}
    cargo = tomllib.loads((TAURI / 'Cargo.toml').read_text(encoding='utf-8'))
    # Platform tables ([target.'cfg(...)'.dependencies]) hold dependencies too.
    sections = [cargo, *cargo.get('target', {}).values()]
    crates = {
        name: _cargo_dep_version(spec)
        for section in sections
        for table in CARGO_DEP_TABLES
        for name, spec in section.get(table, {}).items()
    }
    assert crates
    assert {name: value for name, value in crates.items() if value is not None and not value.startswith('=')} == {}


def test_page_has_no_dialog_permission() -> None:
    """The shell calls tauri-plugin-dialog from Rust only; the page gets no dialog permission (core-protocol.md, close)."""
    capabilities = sorted((TAURI / 'capabilities').glob('*.json'))
    assert capabilities
    granted = [
        perm if isinstance(perm, str) else perm.get('identifier', '')
        for path in capabilities
        for perm in _json(path).get('permissions', [])
    ]
    assert [perm for perm in granted if perm.startswith('dialog:')] == []
    package = _json(APP / 'package.json')
    assert PAGE_DIALOG_PACKAGE not in {**package.get('dependencies', {}), **package.get('devDependencies', {})}
