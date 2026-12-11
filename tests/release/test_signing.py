"""``tools/release/signing.py``: code signing switches on per OS only when all of its secrets are set (F6)."""

import json

import pytest
from signing import SIGNING_SECRETS, WINDOWS_DESCRIPTION, SigningError, main, mode, windows_config
from src_paths import REPO


WORKFLOWS = REPO / '.github' / 'workflows'
PACKAGE_WORKFLOW = WORKFLOWS / 'app-package.yml'
CALLERS = (WORKFLOWS / 'release.yml', WORKFLOWS / 'app.yml')
RUNNER_OSES = ('Windows', 'macOS', 'Linux')


def _all_set(runner_os: str) -> dict[str, str]:
    return {name: f'value of {name}' for name in SIGNING_SECRETS[runner_os.lower()]}


@pytest.mark.parametrize('runner_os', RUNNER_OSES)
def test_no_secrets_leave_signing_off(runner_os: str) -> None:
    assert mode(runner_os, {}) == 'off'


@pytest.mark.parametrize('runner_os', RUNNER_OSES)
def test_empty_secrets_leave_signing_off(runner_os: str) -> None:
    # A secret a caller passes but the repository does not have arrives as an empty string.
    assert mode(runner_os, dict.fromkeys(_all_set(runner_os), '')) == 'off'


@pytest.mark.parametrize('runner_os', RUNNER_OSES)
def test_every_secret_turns_signing_on(runner_os: str) -> None:
    assert mode(runner_os, _all_set(runner_os)) == 'on'


@pytest.mark.parametrize('runner_os', RUNNER_OSES)
def test_another_os_secrets_do_not_turn_signing_on(runner_os: str) -> None:
    others = {k: v for os_name in RUNNER_OSES if os_name != runner_os for k, v in _all_set(os_name).items()}
    assert mode(runner_os, others) == 'off'


@pytest.mark.parametrize('runner_os', RUNNER_OSES)
def test_each_missing_secret_of_a_set_up_group_fails_and_is_named(runner_os: str) -> None:
    for name in SIGNING_SECRETS[runner_os.lower()]:
        env = _all_set(runner_os)
        del env[name]
        with pytest.raises(SigningError, match=name):
            mode(runner_os, env)


def test_an_unknown_os_fails() -> None:
    with pytest.raises(SigningError, match='no signing secrets'):
        mode('Plan9', {})


def test_the_windows_overlay_signs_with_artifact_signing() -> None:
    env = _all_set('Windows')
    command = json.loads(windows_config(env))['bundle']['windows']['signCommand']
    assert command['cmd'] == 'artifact-signing-cli'
    args = command['args']
    assert args[args.index('-e') + 1] == env['AZURE_SIGNING_ENDPOINT']
    assert args[args.index('-a') + 1] == env['AZURE_SIGNING_ACCOUNT']
    assert args[args.index('-c') + 1] == env['AZURE_SIGNING_PROFILE']
    assert args[args.index('-d') + 1] == WINDOWS_DESCRIPTION
    assert args[-1] == '%1'


def test_the_windows_overlay_needs_every_windows_secret() -> None:
    with pytest.raises(SigningError):
        windows_config({})


def test_main_writes_the_mode_and_fails_on_a_partial_group(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in SIGNING_SECRETS['linux']:
        monkeypatch.delenv(name, raising=False)
    assert main(['signing.py', 'mode', 'Linux']) == 0
    assert capsys.readouterr().out == 'off\n'
    monkeypatch.setenv('TAURI_SIGNING_RPM_KEY', 'key')
    assert main(['signing.py', 'mode', 'Linux']) == 1
    assert 'TAURI_SIGNING_RPM_KEY_PASSPHRASE' in capsys.readouterr().err
    assert main(['signing.py', 'sign']) == 2


@pytest.mark.parametrize('name', sorted({name for names in SIGNING_SECRETS.values() for name in names}))
def test_each_signing_secret_reaches_the_package_workflow(name: str) -> None:
    # app-package.yml declares each secret as optional, and both callers pass it by name.
    package = PACKAGE_WORKFLOW.read_text(encoding='utf-8')
    assert f'      {name}:\n        required: false\n' in package
    for caller in CALLERS:
        assert f'{name}: ${{{{ secrets.{name} }}}}' in caller.read_text(encoding='utf-8'), caller.name
