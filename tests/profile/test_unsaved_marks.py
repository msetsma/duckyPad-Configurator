"""F8 §3 and §7: the unsaved marks and the three-way compare of Connect."""

from datetime import UTC, datetime

from dpconfig.adapters.pad_copy_store import deployed, interrupted
from dpconfig.domain.model_digest import digest_snapshot
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings
from dpconfig.service_layer.model_snapshot import KeySnapshot, ModelSnapshot, ProfileSnapshot
from dpconfig.service_layer.pad_compare import ConnectCase, changed_profiles, connect_case, connect_diff
from dpconfig.service_layer.session import TargetUnknown
from dpconfig.service_layer.unsaved_marks import unsaved_marks


SETTINGS = ProfileSettings(
    bg_color=(0, 0, 0),
    kd_color=None,
    dim_unused=False,
    is_landscape=False,
    is_upper_re_halfstep=False,
    is_lower_re_halfstep=False,
)
AT = datetime(2026, 12, 16, tzinfo=UTC)


def _key(slot: int, script: str) -> KeySnapshot:
    config = KeyConfig(number=slot + 1, name='k', name_line2='', color=None, allow_abort=False, dont_repeat=False)
    return KeySnapshot(config, script, '')


def _profile(name: str, *keys: KeySnapshot) -> ProfileSnapshot:
    return ProfileSnapshot(name, SETTINGS, keys)


def _model(*profiles: ProfileSnapshot, header: str = '') -> ModelSnapshot:
    return ModelSnapshot(profiles, header)


def test_a_changed_key_marks_its_profile_and_its_slot() -> None:
    saved = _model(_profile('A', _key(0, 'a'), _key(3, 'b')), _profile('B'))
    now = _model(_profile('A', _key(0, 'a'), _key(4, 'b')), _profile('B'))
    marks = unsaved_marks(now, saved)
    assert [(row.changed, row.slots) for row in marks.profiles] == [(True, (3, 4)), (False, ())]
    assert marks.count == 1


def test_new_moved_and_removed_profiles_and_the_header_count() -> None:
    saved = _model(_profile('A'), _profile('B'), _profile('C', _key(0, 'c')))
    now = _model(_profile('B'), _profile('A'), _profile('New', _key(1, 'n')), header='x')
    marks = unsaved_marks(now, saved)
    assert [(row.changed, row.slots) for row in marks.profiles] == [(True, ()), (True, ()), (True, (1,))]
    assert (marks.removed, marks.header, marks.count) == (1, True, 5)


def test_nothing_is_marked_before_a_load_and_everything_after_a_failed_sync() -> None:
    now = _model(_profile('A', _key(0, 'a')))
    assert unsaved_marks(now, None).count == 0
    assert unsaved_marks(now, TargetUnknown()).profiles[0].slots == (0,)


def test_connect_compares_the_pad_with_its_copy_and_the_last_deploy() -> None:
    last_model = _model(_profile('A', _key(0, 'a')))
    copy = digest_snapshot(_model(_profile('A', _key(0, 'edited'))))
    last = deployed(digest_snapshot(last_model), AT, None)
    assert connect_case(copy, copy, last) is ConnectCase.SAME
    assert connect_case(digest_snapshot(last_model), copy, last) is ConnectCase.COPY_AHEAD
    pad = digest_snapshot(_model(_profile('A', _key(0, 'pad')), _profile('P')))
    assert connect_case(pad, copy, last) is ConnectCase.PAD_CHANGED
    assert connect_case(copy, copy, interrupted(AT)) is ConnectCase.SAME
    assert connect_case(pad, copy, interrupted(AT)) is ConnectCase.PAD_CHANGED
    diff = connect_diff(pad, copy, last)
    assert (diff.changed_on_pad, diff.only_on_pad, diff.only_in_copy, diff.changed_in_copy) == (
        ('A',),
        ('P',),
        (),
        ('A',),
    )
    assert changed_profiles(digest_snapshot(last_model), last) == ()
