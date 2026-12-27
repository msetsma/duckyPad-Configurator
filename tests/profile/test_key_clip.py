"""F22a: copy a key out of a profile and paste it into a slot (``domain.key_clip``).

The trees are the fixture trees loaded as Connect loads them; a Save goes through the real
compiler and writer (``profile_services.service_save``) into a fresh temp folder.
"""

import json
from dataclasses import asdict
from pathlib import Path

import pytest
from profile_services import service_save
from profile_support import TREES, key_at, load_tree, model_snapshot

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.key_clip import KeyClip, KeyClipError, copy_key, paste_key


PRO = DP_MODEL_DUCKYPAD_PRO
DP20 = DP_MODEL_OG_DUCKYPAD
CODING, MEDIA, GAMING = 0, 1, 2
CODING_KEY1 = 0  # name Copy/Text, colour, ab, a release script
CODING_KEY2 = 1  # name Paste, dr, no release script
MEDIA_KEY6 = 5  # name Both, ab, dr, a blank release script


def _pro_tree() -> tuple[list[dp_profile], dp_global_settings]:
    profiles, setting = load_tree(TREES / 'pro_typical', is_dir_for_dp24=True)
    assert [p.name for p in profiles] == ['Coding', 'Media', 'Gaming']
    return profiles, setting


def _with(profiles: list[dp_profile], index: int, profile: dp_profile) -> list[dp_profile]:
    return [profile if i == index else p for i, p in enumerate(profiles)]


def test_copy_key_holds_the_whole_key() -> None:
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    assert clip == KeyClip(
        name='Copy',
        name_line2='Text',
        color=(238, 130, 238),
        allow_abort=True,
        dont_repeat=False,
        press_script='CONTROL c\n',
        release_script='STRING released\n',
    )


def test_clip_is_plain_values_that_survive_json() -> None:
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    assert clip.color is not None
    assert json.loads(json.dumps(asdict(clip))) == {**asdict(clip), 'color': list(clip.color)}


def test_round_trip_within_a_profile() -> None:
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    pasted = paste_key(profiles[CODING], 2, clip, model=PRO)
    assert pasted.replaced is None
    assert copy_key(pasted.profile, 2) == clip
    assert key_at(pasted.profile, 2).index == 3


def test_round_trip_across_profiles() -> None:
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    pasted = paste_key(profiles[GAMING], 0, clip, model=PRO)
    assert copy_key(pasted.profile, 0) == clip
    assert pasted.profile.name == 'Gaming'


def test_paste_leaves_the_input_profile_unchanged() -> None:
    profiles, setting = _pro_tree()
    before = model_snapshot(profiles, setting, TREES / 'pro_typical')
    replaced_key = key_at(profiles[MEDIA], MEDIA_KEY6)
    clip = copy_key(profiles[CODING], CODING_KEY2)
    pasted = paste_key(profiles[MEDIA], MEDIA_KEY6, clip, model=PRO)
    assert model_snapshot(profiles, setting, TREES / 'pro_typical') == before
    assert pasted.profile is not profiles[MEDIA]
    assert pasted.profile.keylist is not profiles[MEDIA].keylist
    assert profiles[MEDIA].keylist[MEDIA_KEY6] is replaced_key


def test_paste_over_a_key_returns_the_key_it_replaced() -> None:
    profiles, _ = _pro_tree()
    old = key_at(profiles[MEDIA], MEDIA_KEY6)
    old_clip = copy_key(profiles[MEDIA], MEDIA_KEY6)
    pasted = paste_key(profiles[MEDIA], MEDIA_KEY6, copy_key(profiles[CODING], CODING_KEY2), model=PRO)
    assert pasted.replaced is old
    assert copy_key(pasted.profile, MEDIA_KEY6) != old_clip
    restored = paste_key(pasted.profile, MEDIA_KEY6, old_clip, model=PRO)
    assert copy_key(restored.profile, MEDIA_KEY6) == old_clip


def test_pasted_key_leaves_no_stale_release_file_on_save(tmp_path: Path) -> None:
    """B4: Coding key 1 has a release script; Coding key 2 has none. Key 2 pasted over key 1 saves no release file."""
    profiles, setting = _pro_tree()
    source = key_at(profiles[CODING], CODING_KEY2)
    assert not source.script_on_release.strip()
    assert key_at(profiles[CODING], CODING_KEY1).script_on_release.strip()
    pasted = paste_key(profiles[CODING], CODING_KEY1, copy_key(profiles[CODING], CODING_KEY2), model=PRO)
    out = tmp_path / 'out'
    service_save(_with(profiles, CODING, pasted.profile), str(out), PRO, setting)
    coding = out / 'profile_Coding'
    assert (coding / 'key1.txt').read_bytes() == (coding / 'key2.txt').read_bytes()
    assert (coding / 'key1.dsb').read_bytes() == (coding / 'key2.dsb').read_bytes()
    assert not (coding / 'key1-release.txt').exists()
    assert not (coding / 'key1-release.dsb').exists()
    config = (coding / 'config.txt').read_text(encoding='utf-8').splitlines()
    assert 'z1 Paste' in config
    assert 'dr 1' in config
    assert 'ab 1' not in config
    assert not any(line.startswith(('x1 ', 'SWCOLOR_1 ')) for line in config)


def test_pasted_key_compiles_to_the_source_bytecode(tmp_path: Path) -> None:
    profiles, setting = _pro_tree()
    pasted = paste_key(profiles[GAMING], 2, copy_key(profiles[CODING], CODING_KEY1), model=PRO)
    out = tmp_path / 'out'
    service_save(_with(profiles, GAMING, pasted.profile), str(out), PRO, setting)
    for suffix in ('.dsb', '-release.dsb', '.txt', '-release.txt'):
        source = (out / 'profile_Coding' / f'key1{suffix}').read_bytes()
        assert (out / 'profile_Gaming' / f'key3{suffix}').read_bytes() == source, suffix


def test_pro_key_pasted_into_a_2020_profile_gets_the_2020_number(tmp_path: Path) -> None:
    """Pro slot 4 (Pro key 5) is 2020 key 4 (``KeyView.number``)."""
    pro_profiles, _ = _pro_tree()
    clip = copy_key(pro_profiles[CODING], CODING_KEY1)
    dp20_profiles, setting = load_tree(TREES / 'dp20_typical', is_dir_for_dp24=False)
    target = dp20_profiles[0]
    pasted = paste_key(target, 4, clip, model=DP20)
    out = tmp_path / 'out'
    service_save(_with(dp20_profiles, 0, pasted.profile), str(out), DP20, setting)
    folder = out / f'profile_{target.name}'
    assert (folder / 'key4.txt').read_text(encoding='utf-8') == clip.press_script
    assert (folder / 'key4-release.txt').read_text(encoding='utf-8') == clip.release_script
    assert 'z4 Copy' in (folder / 'config.txt').read_text(encoding='utf-8').splitlines()


def test_copy_from_an_empty_slot_is_refused() -> None:
    profiles, _ = _pro_tree()
    assert profiles[GAMING].keylist[0] is None
    with pytest.raises(KeyClipError):
        copy_key(profiles[GAMING], 0)
    with pytest.raises(KeyClipError):
        copy_key(profiles[GAMING], len(profiles[GAMING].keylist))


@pytest.mark.parametrize(
    ('model', 'slot'),
    [
        (DP20, 3),  # column 4: a 2020 has no such key
        (DP20, 20),  # a 2020 has no rotary encoders
        (DP20, 36),  # nor expansion channels
        (PRO, 26),  # no model shows the spare pads
        (PRO, -1),
        (PRO, 68),
    ],
)
def test_paste_into_a_slot_the_model_does_not_have_is_refused(model: int, slot: int) -> None:
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    with pytest.raises(KeyClipError):
        paste_key(profiles[GAMING], slot, clip, model=model)


def test_grid_key_pastes_into_a_pro_encoder_slot() -> None:
    """A drag already swaps grid and encoder keys; an encoder key has the same files and options."""
    profiles, _ = _pro_tree()
    clip = copy_key(profiles[CODING], CODING_KEY1)
    pasted = paste_key(profiles[GAMING], 20, clip, model=PRO)
    assert copy_key(pasted.profile, 20) == clip
