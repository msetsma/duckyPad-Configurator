"""Write the updater manifest ``latest.json`` of a release (F2 phase 6.1).

The shell's updater reads ``https://github.com/<repo>/releases/download/<tag>/latest.json``, for the tag the
core's update check names. Each platform entry points at one package of the release and carries its
``.sig``, which app-package.yml makes with the updater key (``tauri signer sign --app-version``).

Each signature is checked before it goes in: it must come from the key whose public half is in
``app/src-tauri/tauri.conf.json`` (the key id matches), and it must name the release's version, which the
app's ``requireSignedVersion`` demands. A wrong signing secret fails here, not in the installed apps.

Run from the repo root, as release.yml does::

    python3 tools/release/updater_manifest.py v5.0.0-alpha.1 msetsma/duckyPad-Configurator dist > latest.json

It writes the manifest to stdout, or exits with status 1 and a message.
"""

import base64
import binascii
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path


__all__ = ['PLATFORMS', 'ManifestError', 'check_signature', 'key_id', 'main', 'manifest', 'read_pubkey']

TAURI_CONF = Path('app') / 'src-tauri' / 'tauri.conf.json'
PACKAGE = 'duckypad-configurator'
# The updater looks up ``<os>-<arch>-<bundle type>``; the names are app-package.yml's release names.
PLATFORMS: Mapping[str, str] = {
    'windows-x86_64-nsis': '{package}_{version}_windows_x64-setup.exe',
    'darwin-aarch64-app': '{package}_{version}_macos_arm64.app.tar.gz',
    'linux-x86_64-deb': '{package}_{version}_linux_amd64.deb',
    'linux-x86_64-rpm': '{package}_{version}_linux_x86_64.rpm',
}


class ManifestError(ValueError):
    """A package or its signature is missing or does not fit the release."""


def _minisign_lines(text: str, what: str) -> list[str]:
    """The lines of a Tauri key or signature: minisign text, base64 encoded once more."""
    try:
        lines = base64.b64decode(text.strip(), validate=True).decode('utf-8').splitlines()
    except (binascii.Error, UnicodeDecodeError) as error:
        message = f'{what} is not a Tauri key or signature: {error}'
        raise ManifestError(message) from error
    if len(lines) < 2:
        message = f'{what} is not a Tauri key or signature'
        raise ManifestError(message)
    return lines


def _key_id_of(line: str, what: str) -> bytes:
    """The 8-byte key id of a minisign key or signature line (after the 2-byte algorithm)."""
    try:
        raw = base64.b64decode(line, validate=True)
    except binascii.Error as error:
        message = f'{what} has no key id: {error}'
        raise ManifestError(message) from error
    return raw[2:10]


def key_id(pubkey: str) -> bytes:
    """The key id of the updater public key ``pubkey`` (as in tauri.conf.json)."""
    return _key_id_of(_minisign_lines(pubkey, 'the public key')[1], 'the public key')


def check_signature(signature: str, expected_key: bytes, version: str, file: str) -> None:
    """Raise ``ManifestError`` unless ``signature`` comes from ``expected_key`` and names ``version``."""
    lines = _minisign_lines(signature, f'{file}.sig')
    if _key_id_of(lines[1], f'{file}.sig') != expected_key:
        message = f'{file}.sig is not signed with the updater key of {TAURI_CONF.as_posix()}'
        raise ManifestError(message)
    trusted = lines[2].removeprefix('trusted comment: ').split('\t') if len(lines) > 2 else []
    if f'version:{version}' not in trusted:
        message = f'{file}.sig is not signed for version {version}'
        raise ManifestError(message)


def read_pubkey(root: Path) -> str:
    """The updater public key in ``tauri.conf.json`` under the repo root ``root``."""
    return json.loads(root.joinpath(TAURI_CONF).read_text(encoding='utf-8'))['plugins']['updater']['pubkey']


def manifest(tag: str, repo: str, dist: Path, pubkey: str, published: datetime) -> dict[str, object]:
    """The ``latest.json`` of release ``tag`` of ``repo``, from the packages and signatures in ``dist``."""
    version = tag.removeprefix('v')
    expected_key = key_id(pubkey)
    platforms: dict[str, dict[str, str]] = {}
    for target, pattern in PLATFORMS.items():
        file = pattern.format(package=PACKAGE, version=version)
        signature_file = dist / f'{file}.sig'
        if not dist.joinpath(file).is_file() or not signature_file.is_file():
            message = f'{file} or its .sig is missing from {dist}'
            raise ManifestError(message)
        signature = signature_file.read_text(encoding='ascii').strip()
        check_signature(signature, expected_key, version, file)
        platforms[target] = {'signature': signature, 'url': f'https://github.com/{repo}/releases/download/{tag}/{file}'}
    return {
        'version': version,
        'notes': f'https://github.com/{repo}/releases/tag/{tag}',
        'pub_date': published.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'platforms': platforms,
    }


def main(argv: Sequence[str]) -> int:
    """Write the manifest of ``argv[1:4]`` (tag, repo, packages folder) to stdout."""
    if len(argv) != 4:
        sys.stderr.write('usage: updater_manifest.py <tag> <owner/repo> <packages folder>\n')
        return 2
    tag, repo, dist = argv[1:4]
    try:
        result = manifest(tag, repo, Path(dist), read_pubkey(Path.cwd()), datetime.now(UTC))
    except ManifestError as error:
        sys.stderr.write(f'{error}\n')
        return 1
    sys.stdout.write(json.dumps(result, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
