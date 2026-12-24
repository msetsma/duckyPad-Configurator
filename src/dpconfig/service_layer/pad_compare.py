"""F8 Â§3 and Â§7: the pad (P), its copy as saved (C) and the pad as the last Deploy left it (L), compared.

Every comparison goes through ``model_digest``: two snapshots are the same when their whole digests
are. L is ``pad_copy_store.LastDeploy``; an interrupted Deploy or a missing record leaves L unknown.

``connect_case`` is the table of Â§3: no copy (A), the same (B), the copy ahead (C), the pad changed (D).
``deploy_line`` is the status bar's Deploy line of Â§7. ``changed_profiles`` lists the profiles of one
digest that differ from another, by name (also the removed ones), for the questions' lists.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from dpconfig.adapters.pad_copy_store import LastDeploy, PadRecord
from dpconfig.domain.model_digest import ModelDigest, digest_snapshot
from dpconfig.service_layer.model_snapshot import ModelSnapshot
from dpconfig.service_layer.session import Session


__all__ = [
    'USER_HEADER',
    'ConnectCase',
    'DeployLine',
    'DeployState',
    'Diff',
    'changed_profiles',
    'connect_case',
    'connect_diff',
    'deploy_line',
    'is_known',
    'listed',
    'same_as_last',
]

USER_HEADER = 'user header'  # how the lists name a changed user header


class ConnectCase(StrEnum):
    """The cases of F8 Â§3 once a copy is found (A, no copy, is decided before any compare)."""

    SAME = 'same'
    COPY_AHEAD = 'copy_ahead'
    PAD_CHANGED = 'pad_changed'


class DeployState(StrEnum):
    """The Deploy line: the pad has the saved copy, not yet, it changed since, or the copy was never deployed."""

    ON_PAD = 'on_pad'
    NOT_DEPLOYED = 'not_deployed'
    PAD_CHANGED = 'pad_changed'
    NEVER_DEPLOYED = 'never_deployed'


@dataclass(frozen=True)
class DeployLine:
    """``state``, and for ``NOT_DEPLOYED`` the profiles that differ from L (the user header counts as one)."""

    state: DeployState
    profiles: int = 0


@dataclass(frozen=True)
class Diff:
    """Case D's lists (§3): in both and changed on the pad since L, only on the pad, only in the copy, and in
    both and changed in the copy since L. Every profile counts as changed when L is unknown.
    ``not_loaded``: the copy's files and folders that its load left out, so no list has them (dpc-sxx)."""

    changed_on_pad: tuple[str, ...]
    only_on_pad: tuple[str, ...]
    only_in_copy: tuple[str, ...]
    changed_in_copy: tuple[str, ...]
    not_loaded: tuple[str, ...] = ()


def is_known(last: LastDeploy | None) -> bool:
    """L is known: a Deploy reached "Done!" and none stopped after its sync since."""
    return last is not None and last.state == 'deployed' and last.whole is not None


def same_as_last(digest: ModelDigest, last: LastDeploy | None) -> bool:
    """``digest`` is what the last Deploy left on the pad."""
    return is_known(last) and last is not None and digest.whole == last.whole


def _named(digest: ModelDigest) -> dict[str, str]:
    return {profile.name: profile.digest for profile in digest.profiles}


def _last_named(last: LastDeploy) -> dict[str, str]:
    return {profile.name: profile.digest for profile in last.profiles}


def _differing(now: dict[str, str], before: dict[str, str]) -> list[str]:
    changed = [name for name, value in now.items() if before.get(name) != value]
    return changed + [name for name in before if name not in now]


def changed_profiles(digest: ModelDigest, last: LastDeploy | None) -> tuple[str, ...]:
    """The profiles of ``digest`` that differ from L, then those L has and ``digest`` lacks; all when L is unknown."""
    if last is None or not is_known(last):
        return tuple(profile.name for profile in digest.profiles)
    names = _differing(_named(digest), _last_named(last))
    if digest.user_header != last.user_header:
        names.append(USER_HEADER)
    return tuple(names)


def connect_case(pad: ModelDigest, copy: ModelDigest, last: LastDeploy | None) -> ConnectCase:
    """Â§3: B when P equals C, C when P equals L, else D (also when L is unknown)."""
    if pad.whole == copy.whole:
        return ConnectCase.SAME
    if same_as_last(pad, last):
        return ConnectCase.COPY_AHEAD
    return ConnectCase.PAD_CHANGED


def connect_diff(pad: ModelDigest, copy: ModelDigest, last: LastDeploy | None) -> Diff:
    """Case D's lists, each list in the order of its side."""
    on_pad, in_copy = _named(pad), _named(copy)
    pad_changed, copy_changed = changed_profiles(pad, last), changed_profiles(copy, last)
    return Diff(
        changed_on_pad=tuple(name for name in pad_changed if name in in_copy or name == USER_HEADER),
        only_on_pad=tuple(name for name in on_pad if name not in in_copy),
        only_in_copy=tuple(name for name in in_copy if name not in on_pad),
        changed_in_copy=tuple(name for name in copy_changed if name in on_pad or name == USER_HEADER),
    )


def _saved_digest(session: Session) -> ModelDigest | None:
    saved = session.saved
    return digest_snapshot(saved) if isinstance(saved, ModelSnapshot) else None


def deploy_line(session: Session) -> DeployLine | None:
    """The Deploy line of the open pad copy; None for an opened folder or nothing open."""
    copy = session.pad_copy
    if copy is None:
        return None
    record: PadRecord | None = copy.record
    if record is None or session.pad_changed:
        return DeployLine(DeployState.PAD_CHANGED)
    last = record.last_deploy
    if last is None:
        return DeployLine(DeployState.NEVER_DEPLOYED)
    if not is_known(last):
        return DeployLine(DeployState.PAD_CHANGED)
    saved = _saved_digest(session)
    if saved is None:  # a Save stopped in its sync: the copy is not known either
        return DeployLine(DeployState.NOT_DEPLOYED, len(session.profiles))
    if saved.whole == last.whole:
        return DeployLine(DeployState.ON_PAD)
    return DeployLine(DeployState.NOT_DEPLOYED, len(changed_profiles(saved, last)))


def listed(names: Sequence[str], limit: int) -> list[str]:
    """``names`` cut at ``limit``, with "and N more" after."""
    shown = list(names[:limit])
    if len(names) > limit:
        shown.append(f'and {len(names) - limit} more')
    return shown
