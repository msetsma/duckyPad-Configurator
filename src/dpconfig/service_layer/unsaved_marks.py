"""F8 §7: what differs from the saved copy, per profile and per key slot (the unsaved marks).

The model now is compared with C, the model as last loaded or saved (``Session.saved``). A profile is
marked when no saved profile has its name (new or renamed), when its settings or any of its keys
differ, or when its place in the list changed. A key slot is marked when its key differs from the
saved profile's key in that slot, also when one of the two has no key there. Every slot of a profile
without a saved twin is marked. Removed profiles have no row: ``removed`` counts them. ``header`` is an
edited user header. Before a load nothing is marked; after a sync that did not end well
(``TargetUnknown``) every profile and every key is.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from dpconfig.service_layer.model_snapshot import KeySnapshot, ModelSnapshot, ProfileSnapshot
from dpconfig.service_layer.session import SavedModel, TargetUnknown


__all__ = ['NO_MARKS', 'ProfileMarks', 'UnsavedMarks', 'unsaved_marks']


@dataclass(frozen=True)
class ProfileMarks:
    """One row of the profile list: whether it is marked, and its marked key slots (0-based)."""

    changed: bool
    slots: tuple[int, ...]


@dataclass(frozen=True)
class UnsavedMarks:
    """A ``ProfileMarks`` per profile row, the removed profiles and the header; ``count`` is "N unsaved"."""

    profiles: tuple[ProfileMarks, ...]
    removed: int
    header: bool

    @property
    def count(self) -> int:
        """The marked profiles, the removed ones and the header."""
        return sum(row.changed for row in self.profiles) + self.removed + int(self.header)


NO_MARKS = UnsavedMarks(profiles=(), removed=0, header=False)


def _slots(profile: ProfileSnapshot) -> Mapping[int, KeySnapshot]:
    return {key.config.number - 1: key for key in profile.keys}


def _changed_slots(now: ProfileSnapshot, saved: ProfileSnapshot | None) -> tuple[int, ...]:
    keys = _slots(now)
    if saved is None:
        return tuple(sorted(keys))
    before = _slots(saved)
    return tuple(slot for slot in sorted(keys.keys() | before.keys()) if keys.get(slot) != before.get(slot))


def _row(index: int, now: ProfileSnapshot, saved: Mapping[str, tuple[int, ProfileSnapshot]]) -> ProfileMarks:
    twin = saved.get(now.name)
    if twin is None:
        return ProfileMarks(changed=True, slots=_changed_slots(now, None))
    place, profile = twin
    slots = _changed_slots(now, profile)
    return ProfileMarks(changed=place != index or profile != now, slots=slots)


def unsaved_marks(now: ModelSnapshot, saved: SavedModel) -> UnsavedMarks:
    """The marks of ``now`` against ``saved`` (``Session.saved``)."""
    if saved is None:
        return UnsavedMarks(profiles=tuple(ProfileMarks(False, ()) for _ in now.profiles), removed=0, header=False)
    if isinstance(saved, TargetUnknown):
        rows = tuple(ProfileMarks(True, _changed_slots(profile, None)) for profile in now.profiles)
        return UnsavedMarks(profiles=rows, removed=0, header=True)
    by_name = {profile.name: (place, profile) for place, profile in enumerate(saved.profiles)}
    rows = tuple(_row(index, profile, by_name) for index, profile in enumerate(now.profiles))
    names = {profile.name for profile in now.profiles}
    removed = sum(profile.name not in names for profile in saved.profiles)
    return UnsavedMarks(profiles=rows, removed=removed, header=now.user_header != saved.user_header)
