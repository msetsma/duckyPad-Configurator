"""App and firmware update checks against the GitHub API, without Tk.

Each check returns an ``UpdateStatus``: an ``IntEnum`` the GUI compares with 0
and 1. Any network or payload error reports ``UNKNOWN`` instead of raising. The
HTTP GET is a parameter (``http_fetch.HttpGet``); the default is
``http_fetch.urllib_get``, which every check calls with ``UPDATE_CHECK_TIMEOUT_S``.
"""

import json
import logging
import re
from collections.abc import Callable, Iterable, Mapping
from enum import IntEnum

from device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from domain_errors import NetworkError
from http_fetch import HttpGet, urllib_get


__all__ = [
    'DP_MODEL_DUCKYPAD_PRO',
    'DP_MODEL_OG_DUCKYPAD',
    'UPDATE_CHECK_TIMEOUT_S',
    'PreReleaseId',
    'UpdateStatus',
    'VersionKey',
    'firmware_url_dp20',
    'firmware_url_dpp',
    'get_firmware_update_status',
    'get_firmware_update_status_dp20',
    'get_firmware_update_status_dpp',
    'get_pc_app_update_status',
    'pc_app_release_url',
    'version_key',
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


def versiontuple(v: str) -> tuple[int, ...]:
    """The dot-separated numbers of ``v`` (leading/trailing ``v`` stripped); ``ValueError`` otherwise.

    A pre-release tag such as ``1.2.3-beta`` raises here; compare versions with
    ``version_key``, which accepts them (B44).
    """
    return tuple(map(int, (v.strip('v').split("."))))


# One pre-release identifier: (0, number, '') sorts below (1, 0, word), as in semver.
PreReleaseId = tuple[int, int, str]
# (numbers, 1 for a release or 0 for a pre-release, pre-release identifiers).
VersionKey = tuple[tuple[int, ...], int, tuple[PreReleaseId, ...]]

_RELEASE_RANK = 1
_PRE_RELEASE_RANK = 0
# Dot-separated identifiers after the numbers: '1.2.3-beta.1' (semver, after '-') or
# '1.10.0rc1' (starting with a letter right after the numbers).
_MORE_IDENTIFIERS = r'(?:\.[0-9A-Za-z-]+)*'
_PRE_RELEASE_VERSION = re.compile(
    r'(?P<core>\d+(?:\.\d+)*)'
    rf'(?:-(?P<dash>[0-9A-Za-z-]+{_MORE_IDENTIFIERS})|(?P<word>[A-Za-z][0-9A-Za-z-]*{_MORE_IDENTIFIERS}))'
)
_PRE_RELEASE_RUN = re.compile(r'\d+|[A-Za-z-]+')


def _pre_release_ids(text: str) -> tuple[PreReleaseId, ...]:
    """'beta.11' -> ((1, 0, 'beta'), (0, 11, '')); 'rc10' -> ((1, 0, 'rc'), (0, 10, ''))."""
    return tuple((0, int(run), '') if run.isdigit() else (1, 0, run) for run in _PRE_RELEASE_RUN.findall(text))


def version_key(v: str) -> VersionKey:
    """A sort key for a version string; a pre-release sorts below its release (B44).

    Every string ``versiontuple`` parses keeps its numbers (``(versiontuple(v), 1, ())``),
    so plain ``x.y.z`` versions compare exactly as before. A pre-release
    (``1.2.3-beta.1``, ``v4.1.0-rc.2``, ``1.10.0rc1``) gets rank 0 and its identifiers,
    compared numerically where they are digits; only one leading ``v`` is dropped, so a
    trailing ``v`` stays in the identifier (``1.0.0-dev``). Anything else raises ``ValueError``.
    """
    match = _PRE_RELEASE_VERSION.fullmatch(v.strip().removeprefix('v'))
    pre_release = None if match is None else (match['dash'] or match['word'])
    if match is None or pre_release is None:
        return versiontuple(v), _RELEASE_RANK, ()
    return versiontuple(match['core']), _PRE_RELEASE_RANK, _pre_release_ids(pre_release)


def _status(this_version: VersionKey, remote_version: VersionKey) -> UpdateStatus:
    return UpdateStatus(int(remote_version > this_version))


def _version_text(value: object) -> str:
    """``value`` if it is a version string; a ``TypeError`` (reported as UNKNOWN) otherwise."""
    if not isinstance(value, str):
        msg = f'version is not a string: {value!r}'
        raise TypeError(msg)
    return value


def get_pc_app_update_status(this_version: str, fetch: HttpGet = urllib_get) -> UpdateStatus:
    """Compare ``this_version`` with the tag of the latest GitHub release."""
    try:
        result_dict = json.loads(fetch(pc_app_release_url, UPDATE_CHECK_TIMEOUT_S))
        this_key = version_key(this_version)
        remote_key = version_key(_version_text(result_dict['tag_name']))
    except _CHECK_ERRORS as e:
        logger.warning('get_pc_app_update_status: %s', e)
        return UpdateStatus.UNKNOWN
    return _status(this_key, remote_key)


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
) -> tuple[str, str]:
    """Return the (this, newest remote) firmware versions; parse and network errors propagate.

    The listing is sorted with ``version_key``, so a pre-release file sorts below its
    release instead of failing the check (B44).
    """
    current_version = dp_info_dict['fw_version']
    file_list = json.loads(fetch(url, UPDATE_CHECK_TIMEOUT_S))
    names = [x['name'] for x in file_list if 'name' in x and 'type' in x and x['type'] == 'file']
    newest = max(versions_of(names), key=version_key)
    return _version_text(current_version), newest


def _check_firmware(
    dp_info_dict: Mapping[str, object],
    label: str,
    url: str,
    versions_of: Callable[[Iterable[str]], list[str]],
    fetch: HttpGet,
) -> UpdateStatus:
    try:
        this_version, remote_version = _firmware_status(dp_info_dict, url, versions_of, fetch)
        status = _status(version_key(this_version), version_key(remote_version))
    except _CHECK_ERRORS as e:
        logger.warning('get_firmware_update_status: %s', e)
        return UpdateStatus.UNKNOWN
    logger.info('%s this: %s remote: %s', label, this_version, remote_version)
    return status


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
