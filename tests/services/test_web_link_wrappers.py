"""Characterize the URL each web_links link wrapper opens (no tkinter needed)."""

from collections.abc import Callable

from dpconfig.entrypoints.common import web_links
from services.golden import assert_golden_json


WRAPPERS: dict[str, Callable[[web_links.OpenUrl], None]] = {
    'open_discord_link': web_links.open_discord_link,
    'app_update_click': web_links.app_update_click,
    'open_profile_autoswitcher_url': web_links.open_profile_autoswitcher_url,
    'open_tindie_store': web_links.open_tindie_store,
    'open_mac_linux_instruction': web_links.open_mac_linux_instruction,
    'script_instruction_click': web_links.script_instruction_click,
    'open_dpp_page': web_links.open_dpp_page,
    'open_duckypad_user_manual_url': web_links.open_duckypad_user_manual_url,
    'open_duckypad_troubleshooting_url': web_links.open_duckypad_troubleshooting_url,
}


def test_wrapper_urls_golden() -> None:
    seen: list[str] = []
    result = {}
    for name, call in WRAPPERS.items():
        seen.clear()
        call(seen.append)
        result[name] = list(seen)
    assert_golden_json('wrapper_urls.json', result)
