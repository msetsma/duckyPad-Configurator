"""Zip the source tree of ``src/`` into ``duckypad_config_<version>_source.zip``.

Run from ``src/``. The archive leaves out the named top-level build files
(``EXCLUDED_TOP_LEVEL``) and every ``__pycache__`` folder at any depth; package
folders and their ``__init__.py`` files are kept on every OS. The PyInstaller
build scripts import ``main_version`` from here.
"""

import platform
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path


__all__ = ['EXCLUDED_TOP_LEVEL', 'main_version', 'read_version', 'zip_command']

MAIN_SCRIPT = 'duckypad_config.py'
EXCLUDED_TOP_LEVEL: tuple[str, ...] = (
    '_build_mac_pyinstaller.py',
    '_build_windows.py',
    '_icon.icns',
    '_icon.ico',
    '_zip_source.py',
    'setup.py',
)
CACHE_DIR = '__pycache__'


def read_version(main_text: str) -> str | None:
    """The quoted value on the ``THIS_VERSION_NUMBER =`` line, None when absent."""
    version = None
    for line in main_text.splitlines(keepends=True):
        if "THIS_VERSION_NUMBER =" in line:
            version = line.replace('\n', '').replace('\r', '').split("'")[-2]
    return version


def main_version() -> str:
    """The app version in the working directory's ``MAIN_SCRIPT``; exits with a message when it has none."""
    version = read_version(Path(MAIN_SCRIPT).read_text(encoding='utf-8'))
    if version is None:
        sys.exit('could not find version number!')
    return version


def zip_command(system: str, zip_name: str) -> Sequence[str] | None:
    """The archiver argv for ``system`` (``platform.system()``), None when unsupported."""
    if system == 'Windows':
        excludes = [f'-x!{name}' for name in EXCLUDED_TOP_LEVEL]
        return ['7z.exe', 'a', zip_name, './', *excludes, f'-xr!{CACHE_DIR}']
    if system in {'Darwin', 'Linux'}:
        excludes = [arg for name in EXCLUDED_TOP_LEVEL for arg in ('-x', name)]
        return ['zip', '-r', zip_name, './', *excludes, '-x', f'*{CACHE_DIR}*']
    return None


def main() -> None:
    """Delete old zips in the working directory, then build the source zip there."""
    command = zip_command(platform.system(), f'duckypad_config_{main_version()}_source.zip')
    if command is None:
        sys.exit('Unsupported OS')
    for old_zip in Path().glob('*.zip'):
        old_zip.unlink()
    subprocess.run(command, check=True)


if __name__ == '__main__':
    main()
