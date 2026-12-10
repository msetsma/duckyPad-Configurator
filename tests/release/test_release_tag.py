"""``tools/release/release_tag.py``: a ``v<version>`` tag releases the new app at that version."""

import json
from pathlib import Path

import pytest
from release_tag import UNRELEASED_APP_VERSION, TagError, classify, main, read_app_version


RELEASED = '5.0.0-alpha.1'


def test_the_app_tag_releases_the_app() -> None:
    assert classify('v5.0.0-alpha.1', RELEASED) == RELEASED


def test_the_unreleased_placeholder_is_never_released() -> None:
    with pytest.raises(TagError, match='before its first release'):
        classify(f'v{UNRELEASED_APP_VERSION}', UNRELEASED_APP_VERSION)


@pytest.mark.parametrize('tag', ['5.0.0-alpha.1', 'v5.0.0-alpha.2', 'v4.1.0-alpha.1', 'app-v5.0.0-alpha.1', ''])
def test_a_tag_not_matching_the_version_is_refused(tag: str) -> None:
    with pytest.raises(TagError, match='does not match'):
        classify(tag, RELEASED)


def _tree(root: Path, app: str) -> Path:
    (root / 'app').mkdir()
    (root / 'app' / 'package.json').write_text(json.dumps({'version': app}), encoding='utf-8')
    return root


def test_read_app_version_reads_package_json(tmp_path: Path) -> None:
    assert read_app_version(_tree(tmp_path, '5.0.0-beta.2')) == '5.0.0-beta.2'


def test_main_writes_the_outputs_for_github(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_tree(tmp_path, RELEASED))
    assert main(['release_tag.py', 'v5.0.0-alpha.1']) == 0
    assert capsys.readouterr().out == 'version=5.0.0-alpha.1\n'


def test_main_refuses_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_tree(tmp_path, RELEASED))
    assert main(['release_tag.py', 'v9.9.9']) == 1
    captured = capsys.readouterr()
    assert (captured.out, 'does not match' in captured.err) == ('', True)


def test_main_without_a_tag_shows_the_usage(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(['release_tag.py']) == 2
    assert 'usage' in capsys.readouterr().err
