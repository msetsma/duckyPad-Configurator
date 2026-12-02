"""The source zip's exclude list (step L0): named top-level build files and ``__pycache__``.

Before L0 the archivers excluded every name matching ``_*``. A hand check
(7-Zip and Info-ZIP, 2026-12-01) showed neither dropped a nested ``__init__.py``,
but both zipped nested ``__pycache__`` folders. The archive itself is checked by
hand when the list changes; these tests pin the argv.
"""

from src_paths import SRC

import _zip_source


def test_reads_the_version_line() -> None:
    text = "x = 1\nTHIS_VERSION_NUMBER = '4.2.0'\n"
    assert _zip_source.read_version(text) == '4.2.0'


def test_no_version_line() -> None:
    assert _zip_source.read_version('x = 1\n') is None


def test_reads_the_real_entry_script() -> None:
    assert _zip_source.read_version((SRC / _zip_source.MAIN_SCRIPT).read_text(encoding='utf-8'))


def test_windows_argv() -> None:
    assert _zip_source.zip_command('Windows', 'out.zip') == [
        '7z.exe',
        'a',
        'out.zip',
        './',
        '-x!_build_mac_pyinstaller.py',
        '-x!_build_windows.py',
        '-x!_icon.icns',
        '-x!_icon.ico',
        '-x!_zip_source.py',
        '-x!setup.py',
        '-xr!__pycache__',
    ]


def test_posix_argv() -> None:
    expected = [
        'zip',
        '-r',
        'out.zip',
        './',
        '-x',
        '_build_mac_pyinstaller.py',
        '-x',
        '_build_windows.py',
        '-x',
        '_icon.icns',
        '-x',
        '_icon.ico',
        '-x',
        '_zip_source.py',
        '-x',
        'setup.py',
        '-x',
        '*__pycache__*',
    ]
    assert _zip_source.zip_command('Darwin', 'out.zip') == expected
    assert _zip_source.zip_command('Linux', 'out.zip') == expected


def test_unsupported_os() -> None:
    assert _zip_source.zip_command('Java', 'out.zip') is None


def test_every_top_level_build_file_is_excluded() -> None:
    build_files = sorted(path.name for path in SRC.iterdir() if path.is_file() and path.name.startswith('_'))
    assert [name for name in build_files if name not in _zip_source.EXCLUDED_TOP_LEVEL] == []
