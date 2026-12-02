"""Run the PyInstaller build scripts with a fake PyInstaller: version, archive names and content (B91).

Each script runs with ``runpy`` in a temp folder that holds a small
``duckypad_config.py``, on every OS (``sys.platform`` is patched). The fake
``PyInstaller.__main__.run`` writes the ``dist`` tree the real one would.
"""

import os
import runpy
import sys
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from types import ModuleType

import pytest
from src_paths import SRC


WINDOWS = '_build_windows.py'
MACOS = '_build_mac_pyinstaller.py'
PLATFORMS = {WINDOWS: 'win32', MACOS: 'darwin'}
MAC_NAME = 'duckypad_config_9_8_7_macOS_ARM'
WINDOWS_NAME = 'duckypad_config_9.8.7_win10_x64'


@pytest.fixture
def run_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str, str], list[list[str]]]:
    """Run one build script over an entry script with this text; returns PyInstaller's argvs."""
    calls: list[list[str]] = []

    def _pyinstaller_run(argv: Sequence[str]) -> None:
        calls.append(list(argv))
        dist = Path('dist')
        is_one_file = '--onefile' in argv
        target = dist / MAC_NAME if is_one_file else dist / 'duckypad_config' / 'duckypad_config.exe'
        target.parent.mkdir(parents=True)
        target.write_bytes(b'app')

    def _run(script: str, main_text: str) -> list[list[str]]:
        package, main = ModuleType('PyInstaller'), ModuleType('PyInstaller.__main__')
        monkeypatch.setattr(main, 'run', _pyinstaller_run, raising=False)
        monkeypatch.setattr(package, '__main__', main, raising=False)
        monkeypatch.setitem(sys.modules, 'PyInstaller', package)
        monkeypatch.setitem(sys.modules, 'PyInstaller.__main__', main)
        monkeypatch.setattr(os, 'system', lambda _command: 0)
        monkeypatch.setattr(sys, 'platform', PLATFORMS[script])
        monkeypatch.chdir(tmp_path)
        Path('duckypad_config.py').write_text(main_text, encoding='utf-8')
        runpy.run_path(str(SRC / script), run_name='__main__')
        return calls

    return _run


MAIN_TEXT = "x = 'é'\nTHIS_VERSION_NUMBER = '9.8.7'\n"


def test_windows_build_names(run_build: Callable[[str, str], list[list[str]]], tmp_path: Path) -> None:
    assert run_build(WINDOWS, MAIN_TEXT) == [['duckypad_config.py', '--icon=_icon.ico', '--collect-all=certifi']]
    assert sorted(path.name for path in tmp_path.iterdir()) == ['duckypad_config.py', f'{WINDOWS_NAME}.zip']
    with zipfile.ZipFile(tmp_path / f'{WINDOWS_NAME}.zip') as archive:
        assert archive.namelist() == ['duckypad_config.exe']


def test_macos_build_names(run_build: Callable[[str, str], list[list[str]]], tmp_path: Path) -> None:
    assert run_build(MACOS, MAIN_TEXT) == [
        ['duckypad_config.py', '--icon=_icon.icns', '--onefile', f'--name={MAC_NAME}']
    ]
    assert sorted(path.name for path in tmp_path.iterdir()) == ['duckypad_config.py', MAC_NAME, f'{MAC_NAME}.zip']
    with zipfile.ZipFile(tmp_path / f'{MAC_NAME}.zip') as archive:
        assert sorted(archive.namelist()) == ['README.txt', MAC_NAME, 'run.sh']


@pytest.mark.parametrize('script', [WINDOWS, MACOS])
def test_no_version_line_stops_the_build(
    run_build: Callable[[str, str], list[list[str]]], tmp_path: Path, script: str
) -> None:
    old_zip = tmp_path / 'duckypad_old.zip'
    old_zip.write_bytes(b'')
    with pytest.raises(SystemExit) as stopped:
        run_build(script, 'x = 1\n')
    assert stopped.value.code == 'could not find version number!'
    assert old_zip.exists()
