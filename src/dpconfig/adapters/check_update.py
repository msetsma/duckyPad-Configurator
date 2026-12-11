"""App and firmware update checks against the GitHub API.

Each check returns an ``UpdateStatus`` (the app check inside an ``AppUpdateCheck``),
which ``update_label`` turns into the label. Any network or payload error reports ``UNKNOWN`` instead of raising. The
HTTP GET is a parameter (``http_fetch.HttpGet``); the default is
``http_fetch.urllib_get``, which every check calls with ``UPDATE_CHECK_TIMEOUT_S``.
"""

import json
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import IntEnum

from dpconfig.adapters.http_fetch import HttpGet, urllib_get
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import NetworkError
from dpconfig.domain.fw_window import STOCK_FORK_API, fork_api_of
from dpconfig.domain.version_order import VersionKey, version_key


__all__ = [
    'DP_MODEL_DUCKYPAD_PRO',
    'DP_MODEL_OG_DUCKYPAD',
    'UPDATE_CHECK_TIMEOUT_S',
    'AppUpdateCheck',
    'UpdateStatus',
    'firmware_url_dp20',
    'firmware_url_dpp',
    'get_firmware_update_status',
    'get_firmware_update_status_dp20',
    'get_firmware_update_status_dpp',
    'get_pc_app_update',
    'pc_app_release_url',
]

# B176: the fork publishes alpha and beta builds as pre-releases, which ``releases/latest`` never returns.
pc_app_release_url = "https://api.github.com/repos/msetsma/duckyPad-Configurator/releases"
firmware_url_dpp = 'https://api.github.com/repos/dekuNukem/duckyPad-Pro/contents/firmware?ref=master'
firmware_url_dp20 = 'https://api.github.com/repos/dekuNukem/duckyPad/contents/firmware?ref=master'

logger = logging.getLogger(__name__)

UPDATE_CHECK_TIMEOUT_S = 2

_CHECK_ERRORS = (NetworkError, ValueError, LookupError, TypeError, AttributeError)


class UpdateStatus(IntEnum):
    """Result of an update check; ``update_label`` compares with these members."""

    NO_UPDATE = 0
    UPDATE_AVAILABLE = 1
    UNKNOWN = 2


@dataclass(frozen=True)
class AppUpdateCheck:
    """The app update check: its status and the tag of the newest release, None when the check failed.

    The shell installs the release of ``newest_tag`` (F2 6.1): its updater manifest is that release's asset.
    """

    status: UpdateStatus
    newest_tag: str | None = None


def _status(this_version: VersionKey, remote_version: VersionKey) -> UpdateStatus:
    return UpdateStatus(int(remote_version > this_version))


def _version_text(value: object) -> str:
    """``value`` if it is a version string; a ``TypeError`` (reported as UNKNOWN) otherwise."""
    if not isinstance(value, str):
        msg = f'version is not a string: {value!r}'
        raise TypeError(msg)
    return value


def get_pc_app_update(this_version: str, fetch: HttpGet = urllib_get) -> AppUpdateCheck:
    """Compare ``this_version`` with the highest release tag, pre-releases included (B176).

    The API lists the newest releases first (30 per page); an empty list is UNKNOWN.
    """
    try:
        releases = json.loads(fetch(pc_app_release_url, UPDATE_CHECK_TIMEOUT_S))
        this_key = version_key(this_version)
        newest = max((_version_text(release['tag_name']) for release in releases), key=version_key)
    except _CHECK_ERRORS as e:
        logger.warning('get_pc_app_update: %s', e)
        return AppUpdateCheck(UpdateStatus.UNKNOWN)
    return AppUpdateCheck(_status(this_key, version_key(newest)), newest)


def _dpp_versions(names: Iterable[str]) -> list[str]:
    return [d.replace('DPP_FW_', '').replace('.bin', '').split('_')[0] for d in names if d.startswith('DPP_FW_') and d.endswith('.bin')]


def _dp20_versions(names: Iterable[str]) -> list[str]:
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
    """Dispatch on ``dp_info_dict['dp_model']``; an unknown model is UNKNOWN without a request.

    A fork build is UNKNOWN without a request too: it numbers its versions on its own, so
    upstream's releases say nothing about it (B187).
    """
    if fork_api_of(dp_info_dict) != STOCK_FORK_API:
        logger.info('get_firmware_update_status: a fork build (fork API %s): no upstream check', fork_api_of(dp_info_dict))
        return UpdateStatus.UNKNOWN
    if dp_info_dict['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        return get_firmware_update_status_dp20(dp_info_dict, fetch)
    if dp_info_dict['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        return get_firmware_update_status_dpp(dp_info_dict, fetch)
    return UpdateStatus.UNKNOWN
