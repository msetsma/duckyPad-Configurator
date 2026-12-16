"""Digests of a model snapshot (F8): the whole model, each profile and the user header.

A digest is SHA-256 over a canonical JSON of the snapshot: keys sorted, no spaces, UTF-8, and
the format number ``DIGEST_FORMAT`` in the whole model's digest, so a later change of the
canonical form never matches an old digest by chance. Two snapshots that compare equal have
equal digests. The whole digest covers the profile order; a profile's digest covers its name,
its settings and its keys in slot order.

The snapshot (``model_snapshot.ModelSnapshot``) lives in the service layer, which the domain
does not import, so this module reads it through the protocols below.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Protocol

from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings


__all__ = ['DIGEST_FORMAT', 'KeyView', 'ModelDigest', 'ProfileDigest', 'ProfileView', 'SnapshotView', 'digest_snapshot']

DIGEST_FORMAT = 1

type _Json = str | int | bool | Sequence[_Json] | dict[str, _Json] | None


class KeyView(Protocol):
    """One key of a snapshot (``model_snapshot.KeySnapshot``)."""

    @property
    def config(self) -> KeyConfig: ...

    @property
    def script(self) -> str: ...

    @property
    def script_on_release(self) -> str: ...


class ProfileView(Protocol):
    """One profile of a snapshot (``model_snapshot.ProfileSnapshot``)."""

    @property
    def name(self) -> str: ...

    @property
    def settings(self) -> ProfileSettings: ...

    @property
    def keys(self) -> Sequence[KeyView]: ...


class SnapshotView(Protocol):
    """A whole snapshot (``model_snapshot.ModelSnapshot``)."""

    @property
    def profiles(self) -> Sequence[ProfileView]: ...

    @property
    def user_header(self) -> str: ...


@dataclass(frozen=True)
class ProfileDigest:
    """A profile's name and the digest of its contents."""

    name: str
    digest: str


@dataclass(frozen=True)
class ModelDigest:
    """The digest of the whole snapshot, one per profile in order, and one of the user header."""

    whole: str
    profiles: tuple[ProfileDigest, ...]
    user_header: str


def _sha256(data: _Json) -> str:
    text = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _key_data(key: KeyView) -> _Json:
    return {'config': asdict(key.config), 'script': key.script, 'script_on_release': key.script_on_release}


def _profile_data(profile: ProfileView) -> _Json:
    return {
        'name': profile.name,
        'settings': asdict(profile.settings),
        'keys': [_key_data(key) for key in profile.keys],
    }


def digest_snapshot(snapshot: SnapshotView) -> ModelDigest:
    """The digests of ``snapshot``: equal snapshots give equal digests."""
    profiles = [_profile_data(profile) for profile in snapshot.profiles]
    whole = _sha256({'format': DIGEST_FORMAT, 'profiles': profiles, 'user_header': snapshot.user_header})
    return ModelDigest(
        whole=whole,
        profiles=tuple(
            ProfileDigest(profile.name, _sha256(data))
            for profile, data in zip(snapshot.profiles, profiles, strict=True)
        ),
        user_header=_sha256({'user_header': snapshot.user_header}),
    )
