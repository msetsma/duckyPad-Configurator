"""``tools/release/release_tag.py``: which app a ``v<version>`` tag builds, and the D12 end of Tk builds."""

import json
from pathlib import Path

import pytest
from release_tag import UNRELEASED_APP_VERSION, Product, Release, TagError, Versions, classify, main, read_versions


TK = '4.1.0-alpha.1'
RELEASED = Versions(tk=TK, app='5.0.0-alpha.1')
UNRELEASED = Versions(tk=TK, app=UNRELEASED_APP_VERSION)


def test_the_new_app_tag_builds_the_new_app() -> None:
    assert classify('v5.0.0-alpha.1', RELEASED) == Release(Product.APP, '5.0.0-alpha.1')


def test_the_tk_tag_builds_tk_before_the_first_new_app_release() -> None:
    assert classify(f'v{TK}', UNRELEASED) == Release(Product.TK, TK)


def test_the_tk_tag_is_refused_once_the_new_app_releases() -> None:
    """D12: the first new-app release ends Tk builds."""
    with pytest.raises(TagError, match='D12'):
        classify(f'v{TK}', RELEASED)


def test_the_unreleased_placeholder_is_never_released() -> None:
    with pytest.raises(TagError, match='before its first release'):
        classify(f'v{UNRELEASED_APP_VERSION}', UNRELEASED)


@pytest.mark.parametrize('tag', ['5.0.0-alpha.1', 'v5.0.0-alpha.2', 'v4.1.0', 'app-v5.0.0-alpha.1', ''])
def test_a_tag_matching_neither_version_is_refused(tag: str) -> None:
    with pytest.raises(TagError, match='matches neither'):
        classify(tag, RELEASED)


def _tree(root: Path, tk: str, app: str) -> Path:
    (root / 'src').mkdir()
    (root / 'src' / 'duckypad_config.py').write_text(f"THIS_VERSION_NUMBER = '{tk}'\n", encoding='utf-8')
    (root / 'app').mkdir()
    (root / 'app' / 'package.json').write_text(json.dumps({'version': app}), encoding='utf-8')
    return root


def test_read_versions_reads_both_sources(tmp_path: Path) -> None:
    assert read_versions(_tree(tmp_path, TK, '5.0.0-beta.2')) == Versions(tk=TK, app='5.0.0-beta.2')


def test_main_writes_the_outputs_for_github(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_tree(tmp_path, TK, '5.0.0-alpha.1'))
    assert main(['release_tag.py', 'v5.0.0-alpha.1']) == 0
    assert capsys.readouterr().out == 'product=app\nversion=5.0.0-alpha.1\n'


def test_main_refuses_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(_tree(tmp_path, TK, '5.0.0-alpha.1'))
    assert main(['release_tag.py', 'v9.9.9']) == 1
    captured = capsys.readouterr()
    assert (captured.out, 'matches neither' in captured.err) == ('', True)


def test_main_without_a_tag_shows_the_usage(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(['release_tag.py']) == 2
    assert 'usage' in capsys.readouterr().err


def test_a_main_file_without_a_version_line_is_refused(tmp_path: Path) -> None:
    root = _tree(tmp_path, TK, '5.0.0-alpha.1')
    (root / 'src' / 'duckypad_config.py').write_text('nothing here\n', encoding='utf-8')
    with pytest.raises(TagError, match='THIS_VERSION_NUMBER'):
        read_versions(root)
