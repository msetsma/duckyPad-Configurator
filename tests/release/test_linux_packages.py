"""The udev rule inside the new app's .deb and .rpm (F2 phase 5.4): one rule file, its reload hook, one path.

``app/src-tauri/release.conf.json`` installs ``tools/hw/41-duckypad.rules`` itself (no copy that could drift)
as ``connect_prompts.UDEV_RULE_PATH``, the path the core's Connect hint names, and runs
``app/src-tauri/linux/udev-reload.sh`` after install and after removal. The hook must never fail the
package operation. ``app-package.yml`` checks the built packages; these tests check the sources.
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
from src_paths import REPO

from dpconfig.service_layer import connect_prompts


TAURI_DIR = REPO / 'app' / 'src-tauri'  # the Tauri CLI resolves the bundle's paths from here
RELEASE_CONF = TAURI_DIR / 'release.conf.json'
RULE = REPO / 'tools' / 'hw' / '41-duckypad.rules'
HOOK = TAURI_DIR / 'linux' / 'udev-reload.sh'
PACKAGE_WORKFLOW = REPO / '.github' / 'workflows' / 'app-package.yml'
FORMS = ('deb', 'rpm')
NOT_SOURCE_DIRS = frozenset({'node_modules', 'target', 'dist', 'build', '__pycache__'})
PING = 'control --ping'
RELOAD = 'control --reload-rules'
TRIGGER = 'trigger --subsystem-match=usb --subsystem-match=hidraw'
no_posix_shell = pytest.mark.skipif(sys.platform == 'win32', reason='the hook runs under /bin/sh on Linux')


def _bundle(form: str) -> dict[str, object]:
    return json.loads(RELEASE_CONF.read_text(encoding='utf-8'))['bundle']['linux'][form]


@pytest.mark.parametrize('form', FORMS)
def test_each_package_installs_the_rule_of_tools_hw_where_the_hint_says(form: str) -> None:
    files = _bundle(form)['files']
    assert isinstance(files, dict)
    assert list(files) == [connect_prompts.UDEV_RULE_PATH]
    assert (TAURI_DIR / files[connect_prompts.UDEV_RULE_PATH]).resolve() == RULE.resolve()


@pytest.mark.parametrize('form', FORMS)
def test_each_package_runs_the_hook_after_install_and_after_removal(form: str) -> None:
    bundle = _bundle(form)
    for key in ('postInstallScript', 'postRemoveScript'):
        assert (TAURI_DIR / str(bundle[key])).resolve() == HOOK.resolve()
    assert 'preInstallScript' not in bundle
    assert 'preRemoveScript' not in bundle


def _rule_files() -> list[Path]:
    found = []
    for folder, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in NOT_SOURCE_DIRS and not d.startswith('.')]
        found.extend(Path(folder) / name for name in names if name.endswith('.rules'))
    return found


def test_the_repo_holds_one_udev_rule() -> None:
    """One source of truth: no copy of the rule beside the one in tools/hw."""
    assert [p.resolve() for p in _rule_files()] == [RULE.resolve()]


def test_the_package_workflow_checks_the_rule_and_the_hook_in_both_packages() -> None:
    workflow = PACKAGE_WORKFLOW.read_text(encoding='utf-8')
    for needle in (
        'tools/hw/41-duckypad.rules',
        connect_prompts.UDEV_RULE_PATH.lstrip('/'),
        HOOK.relative_to(REPO).as_posix(),
        'postinst postrm',
        '%{POSTIN}',
        '%{POSTUN}',
    ):
        assert needle in workflow


def _run_hook(tmp_path: Path, failing: Sequence[str] | None) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the hook with only a fake ``udevadm`` on PATH (None: no udevadm) that fails the ``failing`` calls."""
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    log = tmp_path / 'udevadm.log'
    if failing is not None:
        patterns = '|'.join(f'"{call}"' for call in failing) or '"no call fails"'
        fake = bin_dir / 'udevadm'
        fake.write_text(
            f'#!/bin/sh\necho "$*" >> "{log}"\ncase "$*" in\n  {patterns}) exit 1 ;;\nesac\nexit 0\n',
            encoding='utf-8',
            newline='\n',
        )
        fake.chmod(0o755)
    done = subprocess.run(
        ['/bin/sh', str(HOOK), 'configure'], env={'PATH': str(bin_dir)}, capture_output=True, text=True, check=False
    )
    calls = log.read_text(encoding='utf-8').splitlines() if log.exists() else []
    return done, calls


@no_posix_shell
def test_the_hook_reloads_the_rules_and_triggers_usb_and_hidraw(tmp_path: Path) -> None:
    done, calls = _run_hook(tmp_path, failing=())
    assert (done.returncode, done.stdout, done.stderr) == (0, '', '')
    assert calls == [PING, RELOAD, TRIGGER]


@no_posix_shell
def test_the_hook_does_nothing_where_udev_does_not_answer(tmp_path: Path) -> None:
    """A container or a chroot: udevadm is there, the daemon is not."""
    done, calls = _run_hook(tmp_path, failing=(PING,))
    assert (done.returncode, done.stdout, done.stderr) == (0, '', '')
    assert calls == [PING]


@no_posix_shell
def test_the_hook_does_nothing_without_udevadm(tmp_path: Path) -> None:
    done, calls = _run_hook(tmp_path, failing=None)
    assert (done.returncode, done.stdout, done.stderr) == (0, '', '')
    assert calls == []


@no_posix_shell
def test_a_failed_reload_or_trigger_prints_a_note_and_never_fails_the_package(tmp_path: Path) -> None:
    done, calls = _run_hook(tmp_path, failing=(RELOAD, TRIGGER))
    assert done.returncode == 0
    assert calls == [PING, RELOAD, TRIGGER]
    assert done.stderr.splitlines() == [
        'duckypad-configurator: udev did not reload its rules; unplug and replug the duckyPad',
        'duckypad-configurator: udev did not apply the rule to plugged-in devices; replug the duckyPad',
    ]
