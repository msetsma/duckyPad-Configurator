import os
import subprocess
import sys
from pathlib import Path

import pytest

from core_process.core_support import ensure_temp_app_data


def test_peer_refuses_non_temporary_app_data_folder(tmp_path: Path) -> None:
    fake_temp = tmp_path / 'temp_root'
    fake_home = tmp_path / 'real_user_home'
    fake_temp.mkdir()
    fake_home.mkdir()

    with pytest.raises(RuntimeError, match='Refusing to run test helper Peer'):
        ensure_temp_app_data(fake_home / 'duckypad_config', temp_root=fake_temp)

    # Prefix-similar sibling directory, temp_root itself, and '..' traversal must all be rejected.
    sibling = tmp_path / 'temp_root_evil'
    sibling.mkdir()
    for bad in (sibling / 'duckypad_config', fake_temp, fake_temp / '..' / 'real_user_home' / 'duckypad_config'):
        with pytest.raises(RuntimeError, match='Refusing to run test helper Peer'):
            ensure_temp_app_data(bad, temp_root=fake_temp)

    # Subdirectory inside temp_root is allowed.
    ensure_temp_app_data(fake_temp / 'sandbox' / 'duckypad_config', temp_root=fake_temp)

    # Importing core_support outside pytest with a non-temp app-data folder must fail before touching real backups.
    env = dict(os.environ)
    for var in ('TMP', 'TEMP', 'TMPDIR'):
        env[var] = str(fake_temp)
    for var in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME'):
        env[var] = str(fake_home)
    tests_dir = Path(__file__).resolve().parents[1]
    src_dir = tests_dir.parent / 'src'
    env['PYTHONPATH'] = os.pathsep.join([str(tests_dir), str(src_dir)])

    result = subprocess.run(
        [sys.executable, '-c', 'from core_process.core_support import Peer'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        env=env,
        timeout=15,
        check=False,
    )
    assert result.returncode != 0
    assert 'Refusing to run test helper Peer' in result.stderr
    assert 'APPDATA' in result.stderr
