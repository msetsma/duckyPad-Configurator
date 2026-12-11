"""Code signing of the new app's packages (F6): on per OS only when all of that OS's secrets are set.

``app-package.yml`` runs it on each runner with the OS's secrets in the environment::

    python tools/release/signing.py mode "$RUNNER_OS"

It writes ``on`` when every secret of the OS's group is set and ``off`` when none is, so a fork or a
repository without certificates builds the unsigned packages as before. A group with only some of its
secrets set exits with status 1 and names the missing ones: a typo in a secret name must not ship an
unsigned release that was meant to be signed.

On Windows, ``windows-config`` writes the Tauri config overlay that signs the shell, the installer and
its uninstaller with Azure Artifact Signing (``artifact-signing-cli``)::

    python tools/release/signing.py windows-config > "$RUNNER_TEMP/sign-windows.conf.json"
"""

import json
import os
import sys
from collections.abc import Mapping, Sequence


__all__ = ['SIGNING_SECRETS', 'SigningError', 'mode', 'windows_config']

# The secrets of each OS, by the lower-case value of RUNNER_OS.
SIGNING_SECRETS: Mapping[str, tuple[str, ...]] = {
    'windows': (
        'AZURE_CLIENT_ID',
        'AZURE_CLIENT_SECRET',
        'AZURE_TENANT_ID',
        'AZURE_SIGNING_ENDPOINT',
        'AZURE_SIGNING_ACCOUNT',
        'AZURE_SIGNING_PROFILE',
    ),
    'macos': (
        'APPLE_CERTIFICATE',
        'APPLE_CERTIFICATE_PASSWORD',
        'APPLE_SIGNING_IDENTITY',
        'APPLE_API_ISSUER',
        'APPLE_API_KEY',
        'APPLE_API_KEY_P8',
    ),
    'linux': ('TAURI_SIGNING_RPM_KEY', 'TAURI_SIGNING_RPM_KEY_PASSPHRASE'),
}
# The publisher name Windows shows for the signed files.
WINDOWS_DESCRIPTION = 'duckyPad Configurator'


class SigningError(ValueError):
    """The signing secrets of an OS are set in part, or the OS is unknown."""


def mode(runner_os: str, env: Mapping[str, str]) -> str:
    """``on`` when every signing secret of ``runner_os`` is set in ``env``, ``off`` when none is."""
    names = SIGNING_SECRETS.get(runner_os.lower())
    if names is None:
        message = f'no signing secrets are known for the OS {runner_os}'
        raise SigningError(message)
    missing = [name for name in names if not env.get(name)]
    if not missing:
        return 'on'
    if len(missing) == len(names):
        return 'off'
    message = f'{runner_os} signing is set up in part; set or remove these secrets too: {", ".join(missing)}'
    raise SigningError(message)


def windows_config(env: Mapping[str, str]) -> str:
    """The Tauri config overlay whose ``signCommand`` signs with Azure Artifact Signing."""
    if mode('windows', env) != 'on':
        message = 'Windows signing is off; the overlay needs every Windows signing secret'
        raise SigningError(message)
    args = [
        '-e',
        env['AZURE_SIGNING_ENDPOINT'],
        '-a',
        env['AZURE_SIGNING_ACCOUNT'],
        '-c',
        env['AZURE_SIGNING_PROFILE'],
        '-d',
        WINDOWS_DESCRIPTION,
        '%1',
    ]
    overlay = {'bundle': {'windows': {'signCommand': {'cmd': 'artifact-signing-cli', 'args': args}}}}
    return json.dumps(overlay)


def main(argv: Sequence[str]) -> int:
    """Run the command in ``argv[1:]`` against the process environment."""
    command = list(argv[1:])
    is_config = command == ['windows-config']
    if not is_config and (len(command) != 2 or command[0] != 'mode'):
        sys.stderr.write('usage: signing.py mode <RUNNER_OS> | signing.py windows-config\n')
        return 2
    try:
        output = windows_config(os.environ) if is_config else mode(command[1], os.environ)
    except SigningError as error:
        sys.stderr.write(f'{error}\n')
        return 1
    sys.stdout.write(f'{output}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
