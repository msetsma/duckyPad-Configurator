"""App and firmware update checks against the GitHub API, without Tk.

Each check returns an ``UpdateStatus``: an ``IntEnum`` the GUI compares with 0
and 1. Any network or payload error reports ``UNKNOWN`` instead of raising. The
HTTP GET is a parameter (``http_fetch.HttpGet``); the default is
``http_fetch.urllib_get``, which every check calls with ``UPDATE_CHECK_TIMEOUT_S``.
"""

import json
import logging
from collections.abc import Callable, Iterable, Mapping
from enum import IntEnum

from domain_errors import NetworkError
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from http_fetch import HttpGet, urllib_get


__all__ = [
    'DP_MODEL_DUCKYPAD_PRO',
    'DP_MODEL_OG_DUCKYPAD',
    'UPDATE_CHECK_TIMEOUT_S',
    'UpdateStatus',
    'firmware_url_dp20',
    'firmware_url_dpp',
    'get_firmware_update_status',
    'get_firmware_update_status_dp20',
    'get_firmware_update_status_dpp',
    'get_pc_app_update_status',
    'pc_app_release_url',
    'versiontuple',
]

pc_app_release_url = "https://api.github.com/repos/duckyPad/duckyPad-Configurator/releases/latest"
firmware_url_dpp = 'https://api.github.com/repos/dekuNukem/duckyPad-Pro/contents/firmware?ref=master'
firmware_url_dp20 = 'https://api.github.com/repos/dekuNukem/duckyPad/contents/firmware?ref=master'

logger = logging.getLogger(__name__)

# Seconds every check (app, Pro firmware, 2020 firmware) waits for GitHub (B20).
UPDATE_CHECK_TIMEOUT_S = 2

# Every error a check reports as UNKNOWN: the request (NetworkError from http_fetch),
# and JSON, listing and version parse errors (ValueError covers JSONDecodeError and
# UnicodeDecodeError; LookupError a missing key or an empty listing; TypeError and
# AttributeError a payload of the wrong shape).
_CHECK_ERRORS = (NetworkError, ValueError, LookupError, TypeError, AttributeError)


class UpdateStatus(IntEnum):
    """Result of an update check; the values are the ints the GUI compares with."""

    NO_UPDATE = 0
    UPDATE_AVAILABLE = 1
    UNKNOWN = 2


def versiontuple(v):
    return tuple(map(int, (v.strip('v').split("."))))


def _status(this_version: tuple[int, ...], remote_version: tuple[int, ...]) -> UpdateStatus:
    return UpdateStatus(int(remote_version > this_version))


def get_pc_app_update_status(this_version: str, fetch: HttpGet = urllib_get) -> UpdateStatus:
    """Compare ``this_version`` with the tag of the latest GitHub release."""
    try:
        result_dict = json.loads(fetch(pc_app_release_url, UPDATE_CHECK_TIMEOUT_S))
        this_tuple = versiontuple(this_version)
        remote_tuple = versiontuple(result_dict['tag_name'])
    except _CHECK_ERRORS as e:
        logger.warning('get_pc_app_update_status: %s', e)
        return UpdateStatus.UNKNOWN
    return _status(this_tuple, remote_tuple)


def _dpp_versions(names: Iterable[str]) -> list[str]:
    # 'DPP_FW_3.10.0_<hash>.bin' -> '3.10.0'
    return [d.replace('DPP_FW_', '').replace('.bin', '').split('_')[0] for d in names if d.startswith('DPP_FW_') and d.endswith('.bin')]


def _dp20_versions(names: Iterable[str]) -> list[str]:
    # 'duckypad_v1.10.0.dfu' -> '1.10.0'
    return [d.replace('duckypad_v', '').replace('.dfu', '') for d in names if d.startswith('duckypad_v') and d.endswith('.dfu')]


def _firmware_status(
    dp_info_dict: Mapping[str, object],
    url: str,
    versions_of: Callable[[Iterable[str]], list[str]],
    fetch: HttpGet,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Return (this, newest remote) firmware version tuples; parse and network errors propagate."""
    current_version = dp_info_dict['fw_version']
    file_list = json.loads(fetch(url, UPDATE_CHECK_TIMEOUT_S))
    names = [x['name'] for x in file_list if 'name' in x and 'type' in x and x['type'] == 'file']
    dfu_list = versions_of(names)
    dfu_list.sort(key=lambda s: list(map(int, s.split('.'))))
    return versiontuple(current_version), versiontuple(dfu_list[-1])


def _check_firmware(
    dp_info_dict: Mapping[str, object],
    label: str,
    url: str,
    versions_of: Callable[[Iterable[str]], list[str]],
    fetch: HttpGet,
) -> UpdateStatus:
    try:
        this_version, remote_version = _firmware_status(dp_info_dict, url, versions_of, fetch)
    except _CHECK_ERRORS as e:
        logger.warning('get_firmware_update_status: %s', e)
        return UpdateStatus.UNKNOWN
    logger.info('%s this: %s remote: %s', label, this_version, remote_version)
    return _status(this_version, remote_version)


def get_firmware_update_status_dpp(dp_info_dict: Mapping[str, object], fetch: HttpGet = urllib_get) -> UpdateStatus:
    """Check a duckyPad Pro's firmware against the newest ``DPP_FW_*.bin`` on GitHub."""
    return _check_firmware(dp_info_dict, 'DP24', firmware_url_dpp, _dpp_versions, fetch)


def get_firmware_update_status_dp20(dp_info_dict: Mapping[str, object], fetch: HttpGet = urllib_get) -> UpdateStatus:
    """Check a duckyPad 2020's firmware against the newest ``duckypad_v*.dfu`` on GitHub.

    The GitHub listing request gives up after UPDATE_CHECK_TIMEOUT_S (B20), so a slow
    or unreachable API reports UNKNOWN instead of freezing Connect.
    """
    return _check_firmware(dp_info_dict, 'DP20', firmware_url_dp20, _dp20_versions, fetch)


def get_firmware_update_status(dp_info_dict: Mapping[str, object], fetch: HttpGet = urllib_get) -> UpdateStatus:
    """Dispatch on ``dp_info_dict['dp_model']``; an unknown model is UNKNOWN without a request."""
    if dp_info_dict['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        return get_firmware_update_status_dp20(dp_info_dict, fetch)
    if dp_info_dict['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        return get_firmware_update_status_dpp(dp_info_dict, fetch)
    return UpdateStatus.UNKNOWN
