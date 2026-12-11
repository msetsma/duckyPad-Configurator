"""``tools/release/updater_manifest.py``: the ``latest.json`` the shell's updater reads (F2 6.1)."""

import base64
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from updater_manifest import PLATFORMS, ManifestError, check_signature, key_id, main, manifest, read_pubkey


ROOT = Path(__file__).resolve().parents[2]
TAG = 'v5.0.0-alpha.1'
VERSION = '5.0.0-alpha.1'
REPO = 'msetsma/duckyPad-Configurator'
KEY = bytes(range(8))
OTHER_KEY = bytes(range(8, 16))
PUBLISHED = datetime(2026, 12, 10, 20, 0, 0, tzinfo=UTC)
# `tauri signer sign --app-version 5.0.0-alpha.1` of a scratch file, with the private key of the committed public key.
REAL_SIGNATURE = (
    'dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVRTGU0QkorV0paZkhTVjBNOFo4cjMvWkZVUW03L1pM'
    'VWJUQUJyMnhnMzduNU9uamxMN2szc2FjZDZGK3Ivbmt1eXppd0lrQlNYbFdIKzh5YjlSVTNXckFra3VzL1JFSGc4PQp0cnVzdGVkIGNvbW1lbnQ6'
    'IHRpbWVzdGFtcDoxNzk2OTUyMTUxCWZpbGU6YmxvYi5iaW4JdmVyc2lvbjo1LjAuMC1hbHBoYS4xCnBSeTNYNjJab1ZLcmx1b3V4OWZaTmdoNmtU'
    'SzducTF5akJYNHlGSVBDNERlbThBQlhuY015N1ZiSjhvazZUbytFYmV1Y29UUndiRnY4Q1RqTy9ZSkFRPT0K'
)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')


def _pubkey(key: bytes) -> str:
    return _b64(f'untrusted comment: minisign public key\n{_b64(b"Ed" + key + bytes(32))}\n'.encode())


def _signature(key: bytes, version: str) -> str:
    text = (
        f'untrusted comment: signature from tauri secret key\n{_b64(b"ED" + key + bytes(64))}\n'
        f'trusted comment: timestamp:1\tfile:x\tversion:{version}\n{_b64(bytes(64))}\n'
    )
    return _b64(text.encode())


def _dist(tmp_path: Path, key: bytes = KEY, version: str = VERSION) -> Path:
    for pattern in PLATFORMS.values():
        name = pattern.format(package='duckypad-configurator', version=VERSION)
        tmp_path.joinpath(name).write_bytes(b'package')
        tmp_path.joinpath(f'{name}.sig').write_text(_signature(key, version), encoding='ascii')
    return tmp_path


def test_the_manifest_points_each_platform_at_its_signed_package(tmp_path: Path) -> None:
    result = manifest(TAG, REPO, _dist(tmp_path), _pubkey(KEY), PUBLISHED)
    download = f'https://github.com/{REPO}/releases/download/{TAG}'
    assert result == {
        'version': VERSION,
        'notes': f'https://github.com/{REPO}/releases/tag/{TAG}',
        'pub_date': '2026-12-10T20:00:00Z',
        'platforms': {
            'windows-x86_64-nsis': {
                'signature': _signature(KEY, VERSION),
                'url': f'{download}/duckypad-configurator_{VERSION}_windows_x64-setup.exe',
            },
            'darwin-aarch64-app': {
                'signature': _signature(KEY, VERSION),
                'url': f'{download}/duckypad-configurator_{VERSION}_macos_arm64.app.tar.gz',
            },
            'linux-x86_64-deb': {
                'signature': _signature(KEY, VERSION),
                'url': f'{download}/duckypad-configurator_{VERSION}_linux_amd64.deb',
            },
            'linux-x86_64-rpm': {
                'signature': _signature(KEY, VERSION),
                'url': f'{download}/duckypad-configurator_{VERSION}_linux_x86_64.rpm',
            },
        },
    }


@pytest.mark.parametrize('missing', ['package', 'signature'])
def test_a_missing_package_or_signature_is_refused(tmp_path: Path, missing: str) -> None:
    dist = _dist(tmp_path)
    name = f'duckypad-configurator_{VERSION}_linux_amd64.deb'
    dist.joinpath(name if missing == 'package' else f'{name}.sig').unlink()
    with pytest.raises(ManifestError, match=r'linux_amd64\.deb or its \.sig is missing'):
        manifest(TAG, REPO, dist, _pubkey(KEY), PUBLISHED)


def test_a_signature_from_another_key_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match='not signed with the updater key'):
        manifest(TAG, REPO, _dist(tmp_path, key=OTHER_KEY), _pubkey(KEY), PUBLISHED)


def test_a_signature_for_another_version_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match=r'not signed for version 5\.0\.0-alpha\.1'):
        manifest(TAG, REPO, _dist(tmp_path, version='5.0.0-alpha.0'), _pubkey(KEY), PUBLISHED)


@pytest.mark.parametrize('text', ['not base64!', _b64(b'one line'), _b64(b'\xff\xfe')])
def test_a_signature_that_is_not_a_tauri_signature_is_refused(text: str) -> None:
    with pytest.raises(ManifestError, match='not a Tauri key or signature'):
        check_signature(text, KEY, VERSION, 'x')


def test_the_committed_public_key_checks_a_signature_of_its_private_key() -> None:
    """The key id of tauri.conf.json's public key is the one the updater key signs with."""
    check_signature(REAL_SIGNATURE, key_id(read_pubkey(ROOT)), VERSION, 'scratch')


def test_main_writes_the_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    conf = tmp_path / 'app' / 'src-tauri' / 'tauri.conf.json'
    conf.parent.mkdir(parents=True)
    conf.write_text(json.dumps({'plugins': {'updater': {'pubkey': _pubkey(KEY)}}}), encoding='utf-8')
    dist = tmp_path / 'dist'
    dist.mkdir()
    _dist(dist)
    monkeypatch.chdir(tmp_path)
    assert main(['updater_manifest.py', TAG, REPO, str(dist)]) == 0
    written = json.loads(capsys.readouterr().out)
    assert written['version'] == VERSION
    assert set(written['platforms']) == set(PLATFORMS)


def test_main_reports_a_refused_manifest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(['updater_manifest.py', TAG, REPO, str(tmp_path)]) == 1
    assert 'is missing' in capsys.readouterr().err


def test_main_needs_three_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(['updater_manifest.py', TAG]) == 2
    assert 'usage' in capsys.readouterr().err
