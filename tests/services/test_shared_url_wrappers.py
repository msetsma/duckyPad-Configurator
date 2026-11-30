"""Characterize the URL each shared.py link wrapper opens (no tkinter needed)."""

from collections.abc import Callable

import pytest

import shared
from services.golden import assert_golden_json


WRAPPERS: dict[str, Callable[[], None]] = {
    'open_discord_link': shared.open_discord_link,
    'app_update_click': lambda: shared.app_update_click(None),
    'open_profile_autoswitcher_url': shared.open_profile_autoswitcher_url,
    'open_tindie_store': shared.open_tindie_store,
    'open_mac_linux_instruction': shared.open_mac_linux_instruction,
    'script_instruction_click': lambda: shared.script_instruction_click(None),
    'open_dpp_page': lambda: shared.open_dpp_page(None),
    'open_duckypad_user_manual_url': shared.open_duckypad_user_manual_url,
    'open_duckypad_troubleshooting_url': shared.open_duckypad_troubleshooting_url,
}


def test_wrapper_urls_golden(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(shared, 'open_url_safe', seen.append)
    result = {}
    for name, call in WRAPPERS.items():
        seen.clear()
        call()
        result[name] = list(seen)
    assert_golden_json('wrapper_urls.json', result)
