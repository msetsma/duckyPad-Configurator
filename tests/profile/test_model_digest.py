"""F8 S1: ``model_digest.digest_snapshot`` over a ``ModelSnapshot``."""

from dataclasses import replace

from dpconfig.domain.model_digest import digest_snapshot
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings
from dpconfig.service_layer.model_snapshot import KeySnapshot, ModelSnapshot, ProfileSnapshot


def _key(number: int, script: str = 'STRING hi') -> KeySnapshot:
    return KeySnapshot(KeyConfig(number=number, name=f'k{number}', color=(1, 2, 3)), script, '')


def _profile(name: str, *keys: KeySnapshot) -> ProfileSnapshot:
    return ProfileSnapshot(name, ProfileSettings(), keys)


def _model() -> ModelSnapshot:
    return ModelSnapshot((_profile('Work', _key(1), _key(2)), _profile('Home', _key(3))), 'DEFINE X 1')


def test_equal_snapshots_have_equal_digests() -> None:
    assert digest_snapshot(_model()) == digest_snapshot(_model())


def test_a_key_change_moves_only_its_profile_and_the_whole() -> None:
    before = digest_snapshot(_model())
    model = _model()
    changed = replace(model, profiles=(_profile('Work', _key(1), _key(2, 'STRING bye')), model.profiles[1]))
    after = digest_snapshot(changed)
    assert after.whole != before.whole
    assert after.profiles[0] != before.profiles[0]
    assert after.profiles[1] == before.profiles[1]
    assert after.user_header == before.user_header


def test_the_order_counts_for_the_whole_but_not_for_a_profile() -> None:
    model = _model()
    swapped = digest_snapshot(replace(model, profiles=model.profiles[::-1]))
    before = digest_snapshot(model)
    assert swapped.whole != before.whole
    assert set(swapped.profiles) == set(before.profiles)


def test_the_header_has_its_own_digest() -> None:
    before = digest_snapshot(_model())
    after = digest_snapshot(replace(_model(), user_header='DEFINE X 2'))
    assert after.user_header != before.user_header
    assert after.whole != before.whole
    assert after.profiles == before.profiles


def test_a_digest_is_64_lower_case_hex_digits() -> None:
    digest = digest_snapshot(_model())
    for text in (digest.whole, digest.user_header, *(p.digest for p in digest.profiles)):
        assert len(text) == 64
        assert set(text) <= set('0123456789abcdef')
    assert [p.name for p in digest.profiles] == ['Work', 'Home']
