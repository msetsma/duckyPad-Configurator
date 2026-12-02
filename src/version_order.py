"""Version strings as sort keys: app releases and duckyPad firmware (step L1d).

Pure: no network, no I/O. Moved out of ``check_update`` so ``fw_window`` can
compare firmware versions without importing ``http_fetch`` and ``requests``.
"""

import re


__all__ = ['PreReleaseId', 'VersionKey', 'version_key', 'versiontuple']


def versiontuple(v: str) -> tuple[int, ...]:
    """The dot-separated numbers of ``v`` (leading/trailing ``v`` stripped); ``ValueError`` otherwise.

    A pre-release tag such as ``1.2.3-beta`` raises here; compare versions with
    ``version_key``, which accepts them (B44).
    """
    return tuple(map(int, (v.strip('v').split('.'))))


PreReleaseId = tuple[int, int, str]
VersionKey = tuple[tuple[int, ...], int, tuple[PreReleaseId, ...]]

_RELEASE_RANK = 1
_PRE_RELEASE_RANK = 0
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
