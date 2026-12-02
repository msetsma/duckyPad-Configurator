"""Step 7.10: importing ``duckypad_config`` opens no window, makes no network call and writes nothing.

``import_probe.py`` imports it in a fresh process with ``tkinter.Tk``, the
socket layer and ``darkdetect.isDark`` replaced by functions that raise, under
a home/app-data folder of its own; every blocked attempt is recorded, so one
that a library catches fails the test too. ``app_bootstrap.configure_process()``
runs at import of ``tk_gui`` (which ``duckypad_config`` imports) on purpose (plan §5 item 7; step L1b moved
it out of ``shared``): ``SSL_CERT_FILE`` points at certifi's
bundle before ``main()`` can fetch anything, and its "NOTE TO MYSELF" line is
printed. The welcome lines, the app-data folders, the stdlib load and the
window all wait for ``main()``, which then arms the 500 ms timer and runs
``mainloop``. ``python duckypad_config.py`` and both PyInstaller builds run the
file as ``__main__``, which calls ``main()``.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


HERE = Path(__file__).resolve().parent
PROBE = HERE / 'import_probe.py'
ENTRY_SOURCE = HERE.parent / 'src' / 'duckypad_config.py'
HOME_VARS = ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME')
RUN_TIMEOUT_S = 120


@pytest.fixture(scope='module')
def probe(tmp_path_factory: pytest.TempPathFactory) -> tuple[subprocess.CompletedProcess[str], dict[str, object]]:
    home = tmp_path_factory.mktemp('import_home')
    env = {key: value for key, value in os.environ.items() if key != 'SSL_CERT_FILE'}
    env.update(dict.fromkeys(HOME_VARS, str(home)))
    if sys.platform == 'darwin':
        del env['XDG_DATA_HOME']  # platformdirs honours it on macOS too
    out = home / 'report.json'
    result = subprocess.run(
        [sys.executable, str(PROBE), str(out)],
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_S,
        check=False,
        env=env,
    )
    report = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    return result, report


def test_import_succeeds_with_tk_network_and_darkdetect_blocked(
    probe: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    result, report = probe
    assert result.returncode == 0, result.stderr[-4000:]
    assert report['default_root_is_none'] is True
    assert report['window_built'] is False


def _is_urllib3_ipv6_probe(attempt: dict[str, str]) -> bool:
    """urllib3 binds a socket to ``::1`` at import (``HAS_IPV6 = _has_ipv6('::1')``) and catches the error: local, not network."""
    return (
        attempt['what'] == 'socket.socket'
        and attempt['file'].endswith('urllib3/util/connection.py')
        and attempt['function'] == '_has_ipv6'
        and 'AF_INET6' in attempt['args']
    )


def test_import_attempts_no_blocked_call_even_a_caught_one(
    probe: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    """A blocked call that some library catches still counts; only urllib3's ``::1`` probe is allowed."""
    _, report = probe
    attempts = report['blocked_attempts']
    assert isinstance(attempts, list)
    assert [attempt for attempt in attempts if not _is_urllib3_ipv6_probe(attempt)] == []


def test_import_writes_no_app_data_and_prints_only_shared_note(
    probe: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    result, report = probe
    assert report['app_data_exists'] is False
    assert "NOTE TO MYSELF: Don't forget to include latest DSVM compiler!" in result.stdout
    assert 'Welcome to duckyPad Configurator!' not in result.stdout


def test_ssl_cert_file_is_set_by_import(probe: tuple[subprocess.CompletedProcess[str], dict[str, object]]) -> None:
    """``app_bootstrap.configure_process()`` sets it at import, before ``main()`` makes the first fetch (§5 item 7)."""
    _, report = probe
    assert report['ssl_cert_file'] == report['certifi_where']
    assert Path(str(report['ssl_cert_file'])).is_file()


def test_main_builds_with_the_version_arms_the_timer_then_runs_mainloop(
    probe: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    _, report = probe
    assert report['main_calls'] == [['start_gui', report['version']], ['after', 500, 'repeat_func'], ['mainloop']]


def test_entry_script_imports_only_the_gui_module() -> None:
    """Step L5b: the entry script holds the changelog, the version and ``main``; everything else is in ``tk_gui``."""
    tree = ast.parse(ENTRY_SOURCE.read_text(encoding='utf-8'))
    imports = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom)]
    assert imports == ['from dpconfig.entrypoints.tk import tk_gui']
    assert [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.ClassDef)] == ['main']


def test_running_the_file_calls_main() -> None:
    """The module ends with ``if __name__ == '__main__': main()``, the entry of the source run and both builds."""
    last = ast.parse(ENTRY_SOURCE.read_text(encoding='utf-8')).body[-1]
    assert ast.unparse(last) == "if __name__ == '__main__':\n    main()"
