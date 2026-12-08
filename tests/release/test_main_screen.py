"""``tools/release/main_screen.py``: the screenshot check of the app smoke test, on painted screens."""

import re
from dataclasses import replace

import pytest
from main_screen import DARK, LIGHT, THEMES, Theme, check
from src_paths import REPO

from release.screens import Look, paint


STYLES = REPO / 'app' / 'src' / 'styles.css'
READY = Look()


def _problems(look: Look, screen: tuple[int, int] = (1400, 1000)) -> str:
    return '; '.join(check(paint(look, screen).shot(), scale=look.scale).problems)


@pytest.mark.parametrize('theme', THEMES, ids=lambda t: t.name)
def test_the_ready_main_screen_passes(theme: Theme) -> None:
    verdict = check(paint(replace(READY, theme=theme)).shot())
    assert verdict.passed, verdict.problems
    assert verdict.theme == theme.name


def test_the_frame_is_found() -> None:
    frame = check(paint(READY).shot()).frame
    assert frame is not None
    assert (frame.left, frame.right) == (60, 1340)
    assert (frame.top_bar.start, frame.top_bar.stop) == (50, 102)
    assert frame.stage.start == 103


def test_a_scaled_display_passes_with_its_scale() -> None:
    look = replace(READY, scale=1.5, theme=DARK)
    assert check(paint(look, (2100, 1450)).shot(), scale=1.5).passed


def test_a_core_that_has_not_answered_fails() -> None:
    assert '3 disabled buttons' in _problems(replace(READY, disabled=(True, True, True)))


def test_a_red_status_dot_fails() -> None:
    assert 'error colours' in _problems(replace(READY, error_dot=True))


@pytest.mark.parametrize('theme', THEMES, ids=lambda t: t.name)
def test_an_error_card_fails(theme: Theme) -> None:
    assert 'error colours' in _problems(replace(READY, theme=theme, error_card=True))


def test_a_blank_window_fails() -> None:
    assert 'no stage' in _problems(replace(READY, theme=replace(LIGHT, bg=LIGHT.surface)))


def test_an_overlay_on_the_stage_fails() -> None:
    assert 'no stage' in _problems(replace(READY, overlay=(200, 200, 199)))


def test_a_missing_card_fails() -> None:
    assert 'card' in _problems(replace(READY, card=False))


def test_a_window_taller_than_the_screen_fails() -> None:
    problems = _problems(replace(READY, origin=(60, -40)))
    assert 'no top bar' in problems


def test_an_empty_screen_names_both_themes() -> None:
    problems = _problems(replace(READY, window=(0, 0), card=False))
    assert problems.startswith('light: no stage')
    assert 'dark: no stage' in problems


def _tokens(block: str) -> dict[str, tuple[int, int, int]]:
    found = dict(re.findall(r'--([\w-]+):\s*#([0-9a-fA-F]{6})\b', block))
    return {name: (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)) for name, v in found.items()}


@pytest.mark.parametrize(('theme', 'selector'), [(LIGHT, ':root {'), (DARK, ':root[data-theme="dark"] {')])
def test_the_theme_colours_match_the_app_styles(theme: Theme, selector: str) -> None:
    css = STYLES.read_text(encoding='utf-8')
    block = css[css.index(selector) : css.index('}', css.index(selector))]
    tokens = _tokens(block)
    expected = (tokens['bg'], tokens['surface'], tokens['disabled-bg'], tokens['err'], tokens['err-bg'])
    assert (theme.bg, theme.surface, theme.disabled_bg, theme.err, theme.err_bg) == expected
