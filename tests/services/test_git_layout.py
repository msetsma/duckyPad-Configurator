import random
from pathlib import Path

import pytest

from dpconfig.adapters import profile_store
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain import git_layout
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.dp_constants import BUTTON_RE1_CW, EXP_BUTTON_START
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.git_layout import KeySnapshot, LayoutVerdict, ProfileSnapshot, TreeSnapshot, infer_post_pull_layout
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX


def _snap(name: str, keys: dict[int, tuple[str | None, bytes]]) -> ProfileSnapshot:
    return ProfileSnapshot(
        name=name, keys={n: KeySnapshot(name=kname, press=script) for n, (kname, script) in keys.items()}
    )


def _snapshot_folder(root: Path) -> TreeSnapshot:
    entries: dict[str, str] = {}
    blobs: dict[str, bytes] = {}
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        oid = f'oid:{rel}'
        entries[rel] = oid
        blobs[oid] = path.read_bytes()
    return git_layout.build_tree_snapshot(entries, blobs)


def _model_signature(profiles: list[dp_profile]) -> list[tuple[str, dict[int, tuple[str | None, str, str]]]]:
    out = []
    for p in profiles:
        keys = {slot: (k.name, k.script, k.script_on_release) for slot, k in enumerate(p.keylist) if k is not None}
        out.append((str(p.name), keys))
    return out


def test_layout_decision_table_all_edge_cases() -> None:
    # 1. Only keys 1..3 after pull -> KEEP silently.
    b_123 = TreeSnapshot((_snap('Desk', {1: ('A', b'DELAY 1\n'), 2: ('B', b'DELAY 2\n')}),))
    a_123 = TreeSnapshot((_snap('Desk', {1: ('A', b'DELAY 1\n'), 3: ('C', b'DELAY 3\n')}),))
    assert infer_post_pull_layout(b_123, a_123, old_is_pro=False).verdict == LayoutVerdict.KEEP

    # 2. Unreadable metadata -> UNCLEAR when keys >= 4 exist.
    b_unr = TreeSnapshot((), unreadable=True)
    a_ge4 = TreeSnapshot((_snap('Desk', {5: ('K5', b'DELAY 5\n')}),))
    assert infer_post_pull_layout(b_unr, a_ge4, old_is_pro=True).verdict == LayoutVerdict.UNCLEAR

    # 3. Single unnamed key edited in place -> KEEP silently.
    b_one = TreeSnapshot((_snap('Desk', {7: (None, b'DELAY 10\n')}),))
    a_one = TreeSnapshot((_snap('Desk', {7: (None, b'DELAY 20\n')}),))
    d_one = infer_post_pull_layout(b_one, a_one, old_is_pro=True)
    assert d_one.verdict == LayoutVerdict.KEEP and d_one.is_pro is True

    # 4. Single key moved 4 -> 5 (could be 2020 drag or 2020->Pro convert) -> UNCLEAR.
    b_drag = TreeSnapshot((_snap('Desk', {4: ('A', b'DELAY 4\n')}),))
    a_drag = TreeSnapshot((_snap('Desk', {5: ('A', b'DELAY 4\n')}),))
    assert infer_post_pull_layout(b_drag, a_drag, old_is_pro=False).verdict == LayoutVerdict.UNCLEAR

    # 5. Swap of 2 keys (4:A, 5:B -> 4:B, 5:A on 2020) -> UNCLEAR, never silently switches to Pro.
    b_swap = TreeSnapshot((_snap('Desk', {4: ('A', b'DELAY 4\n'), 5: ('B', b'DELAY 5\n')}),))
    a_swap = TreeSnapshot((_snap('Desk', {4: ('B', b'DELAY 5\n'), 5: ('A', b'DELAY 4\n')}),))
    assert infer_post_pull_layout(b_swap, a_swap, old_is_pro=False).verdict == LayoutVerdict.UNCLEAR

    # 6. Duplicate scripts converted {4,5,6} -> {5,6,7} -> SWITCH to Pro.
    b_dup = TreeSnapshot(
        (_snap('Desk', {4: (None, b'DELAY 10\n'), 5: (None, b'DELAY 10\n'), 6: (None, b'DELAY 10\n')}),)
    )
    a_dup = TreeSnapshot(
        (_snap('Desk', {5: (None, b'DELAY 10\n'), 6: (None, b'DELAY 10\n'), 7: (None, b'DELAY 10\n')}),)
    )
    d_dup = infer_post_pull_layout(b_dup, a_dup, old_is_pro=False)
    assert d_dup.verdict == LayoutVerdict.SWITCH and d_dup.is_pro is True

    # 7. Mixed folder: one profile converted 2020->Pro while another stayed 2020 with keys >= 4 -> UNCLEAR.
    b_mix = TreeSnapshot(
        (
            _snap('P1', {4: ('A', b'1\n'), 5: ('B', b'2\n'), 6: ('C', b'3\n')}),
            _snap('P2', {4: ('X', b'4\n'), 5: ('Y', b'5\n'), 6: ('Z', b'6\n')}),
        )
    )
    a_mix = TreeSnapshot(
        (
            _snap('P1', {5: ('A', b'1\n'), 6: ('B', b'2\n'), 7: ('C', b'3\n')}),
            _snap('P2', {4: ('X', b'4\n'), 5: ('Y', b'5\n'), 6: ('Z', b'6\n')}),
        )
    )
    assert infer_post_pull_layout(b_mix, a_mix, old_is_pro=False).verdict == LayoutVerdict.UNCLEAR

    # 8. Pro -> 2020 with Pro-only keys (4, 8, 12, 16, 20, encoder 21, expansion 37) dropped and shared keys moved -> SWITCH.
    b_pro_drop = TreeSnapshot(
        (
            _snap(
                'Desk',
                {
                    4: ('P4', b'4\n'),
                    5: ('S5', b'5\n'),
                    6: ('S6', b'6\n'),
                    8: ('P8', b'8\n'),
                    16: ('P16', b'16\n'),
                    21: ('Enc', b'21\n'),
                    37: ('Exp', b'37\n'),
                },
            ),
        )
    )
    a_pro_drop = TreeSnapshot((_snap('Desk', {4: ('S5', b'5\n'), 5: ('S6', b'6\n')}),))
    d_pro_drop = infer_post_pull_layout(b_pro_drop, a_pro_drop, old_is_pro=True)
    assert d_pro_drop.verdict == LayoutVerdict.SWITCH and d_pro_drop.is_pro is False

    # 9. Empty profile added keys 4..10 -> UNCLEAR.
    b_empty = TreeSnapshot((_snap('Desk', {}),))
    a_added = TreeSnapshot((_snap('Desk', {4: ('A', b'1\n'), 7: ('B', b'2\n')}),))
    assert infer_post_pull_layout(b_empty, a_added, old_is_pro=False).verdict == LayoutVerdict.UNCLEAR

    # 10. Legacy profile folders without profile_info.txt and scoped subfolder prefix.
    ls_before = (
        '100644 blob oid_b_cfg\tpads/desk/profile1_Desk/config.txt\0'
        '100644 blob oid_b_k4\tpads/desk/profile1_Desk/key4.txt\0'
        '100644 blob oid_b_k5\tpads/desk/profile1_Desk/key5.txt\0'
        '100644 blob oid_other\tpads/other/profile_Other/config.txt\0'
    )
    ls_after = (
        '100644 blob oid_a_cfg\tpads/desk/profile1_Desk/config.txt\0'
        '100644 blob oid_a_k5\tpads/desk/profile1_Desk/key5.txt\0'
        '100644 blob oid_a_k6\tpads/desk/profile1_Desk/key6.txt\0'
        '100644 blob oid_other\tpads/other/profile_Other/config.txt\0'
    )
    blobs = {
        'oid_b_cfg': b'z4 K4\nz5 K5\n',
        'oid_b_k4': b'DELAY 40\n',
        'oid_b_k5': b'DELAY 50\n',
        'oid_a_cfg': b'z5 K4\nz6 K5\n',
        'oid_a_k5': b'DELAY 40\r\n',
        'oid_a_k6': b'DELAY 50\r\n',
        'oid_other': b'z1 X\nz20 Y\n',
    }
    b_legacy = git_layout.build_tree_snapshot(git_layout.parse_tree_entries(ls_before, 'pads/desk/'), blobs)
    a_legacy = git_layout.build_tree_snapshot(git_layout.parse_tree_entries(ls_after, 'pads/desk/'), blobs)
    d_legacy = infer_post_pull_layout(b_legacy, a_legacy, old_is_pro=False)
    assert d_legacy.verdict == LayoutVerdict.SWITCH and d_legacy.is_pro is True


def _random_profiles(rng: random.Random, *, is_pro: bool) -> list[dp_profile]:
    pro_shared_slots = [DP20_TO_DP24_LOOKUP_0IDX[i] for i in range(15)]
    pro_extra_slots = [3, 7, 11, 15, 19, BUTTON_RE1_CW, BUTTON_RE1_CW + 1, EXP_BUTTON_START, EXP_BUTTON_START + 1]
    candidate_slots = [*pro_shared_slots, *pro_extra_slots] if is_pro else pro_shared_slots
    n_profiles = rng.randint(1, 3)
    duplicate_mode = rng.random() < 0.15
    unnamed_mode = rng.random() < 0.2
    profiles: list[dp_profile] = []
    for p_idx in range(n_profiles):
        prof = dp_profile()
        prof.name = f'P{p_idx}_{rng.randint(1, 99)}'
        k_count = rng.randint(0, len(candidate_slots))
        for slot in rng.sample(candidate_slots, k=k_count):
            key = dp_key()
            key.index = slot + 1
            if unnamed_mode:
                key.name = ''
            elif duplicate_mode:
                key.name = 'Same'
            else:
                key.name = f'K{p_idx}_{slot}'
            key.script = 'DELAY 10\n' if duplicate_mode else f'DELAY {(p_idx + 1) * 100 + slot}\n'
            key.script_on_release = '' if rng.random() < 0.8 else f'DELAY {slot + 1}\n'
            prof.keylist[slot] = key
        profiles.append(prof)
    return profiles


def _apply_one_edit(rng: random.Random, edited: list[dp_profile], allowed_slots: list[int]) -> None:
    prof = rng.choice(edited)
    action = rng.choice(['edit_script', 'rename_key', 'delete_key', 'add_key', 'rename_profile'])
    occupied = [s for s, k in enumerate(prof.keylist) if k is not None and s in allowed_slots]
    if action == 'edit_script' and occupied:
        key = prof.keylist[rng.choice(occupied)]
        assert key is not None
        key.script = f'DELAY {rng.randint(500, 999)}\n'
    elif action == 'rename_key' and occupied:
        key = prof.keylist[rng.choice(occupied)]
        assert key is not None
        key.name = f'Ed{rng.randint(1, 99)}'
    elif action == 'delete_key' and occupied:
        prof.keylist[rng.choice(occupied)] = None
    elif action == 'add_key':
        empty = [s for s in allowed_slots if prof.keylist[s] is None]
        if empty:
            slot = rng.choice(empty)
            key = dp_key()
            key.index = slot + 1
            key.name = f'New{rng.randint(1, 99)}'
            key.script = f'DELAY {rng.randint(1000, 1999)}\n'
            prof.keylist[slot] = key
    elif action == 'rename_profile':
        new_name = f'Ren{rng.randint(1, 999)}'
        if all(p.name != new_name for p in edited):
            prof.name = new_name


def _apply_random_edits(rng: random.Random, profiles: list[dp_profile], *, target_is_pro: bool) -> list[dp_profile]:
    pro_shared_slots = [DP20_TO_DP24_LOOKUP_0IDX[i] for i in range(15)]
    pro_extra_slots = [3, 7, 11, 15, 19, BUTTON_RE1_CW, EXP_BUTTON_START]
    allowed_slots = [*pro_shared_slots, *pro_extra_slots] if target_is_pro else pro_shared_slots
    edited = list(profiles)
    for _ in range(rng.randint(0, 4)):
        if edited:
            _apply_one_edit(rng, edited, allowed_slots)
    if rng.random() < 0.15 and len(edited) < 4:
        extra = dp_profile()
        extra.name = f'Add{rng.randint(1, 999)}'
        edited.append(extra)
    if rng.random() < 0.1 and len(edited) > 1:
        edited.pop(rng.randrange(len(edited)))
    return edited


def _run_random_tree_trials(tmp_path: Path, *, trials: int) -> dict[str, int]:
    rng = random.Random(20261222)
    counts = {'silent_keep': 0, 'silent_switch': 0, 'unclear': 0, 'silent_wrong': 0}
    settings = dp_global_settings()
    for trial in range(trials):
        old_is_pro = rng.choice([True, False])
        after_is_pro = rng.choice([True, False])
        before_dir = tmp_path / f't{trial}_before'
        after_dir = tmp_path / f't{trial}_after'

        initial = _random_profiles(rng, is_pro=old_is_pro)
        before_dev = DP_MODEL_DUCKYPAD_PRO if old_is_pro else DP_MODEL_OG_DUCKYPAD
        profile_store.write_profile_tree(
            initial, settings, SaveTarget(str(before_dir), before_dev, compiled=False), SaveHooks()
        )

        loaded = profile_store.load_tree(str(before_dir), is_dir_for_dp24=old_is_pro)
        edited = _apply_random_edits(rng, loaded.profiles, target_is_pro=after_is_pro)
        after_dev = DP_MODEL_DUCKYPAD_PRO if after_is_pro else DP_MODEL_OG_DUCKYPAD
        profile_store.write_profile_tree(
            edited, settings, SaveTarget(str(after_dir), after_dev, compiled=False), SaveHooks()
        )

        before_snap = _snapshot_folder(before_dir)
        after_snap = _snapshot_folder(after_dir)
        decision = infer_post_pull_layout(before_snap, after_snap, old_is_pro=old_is_pro)

        if decision.verdict == LayoutVerdict.UNCLEAR:
            counts['unclear'] += 1
            continue
        assert decision.is_pro is not None
        expected_sig = _model_signature(profile_store.load_tree(str(after_dir), is_dir_for_dp24=after_is_pro).profiles)
        actual_sig = _model_signature(profile_store.load_tree(str(after_dir), is_dir_for_dp24=decision.is_pro).profiles)
        if actual_sig != expected_sig:
            counts['silent_wrong'] += 1
        elif decision.verdict == LayoutVerdict.KEEP:
            counts['silent_keep'] += 1
        else:
            counts['silent_switch'] += 1
    return counts


def test_random_trees_never_silently_pick_wrong_layout(tmp_path: Path) -> None:
    counts = _run_random_tree_trials(tmp_path, trials=200)
    assert counts['silent_wrong'] == 0, counts
    assert counts['silent_keep'] > 60 and counts['silent_switch'] > 60, counts


@pytest.mark.slow
def test_random_trees_1000_trials_never_silently_pick_wrong_layout(tmp_path: Path) -> None:
    counts = _run_random_tree_trials(tmp_path, trials=1000)
    assert counts['silent_wrong'] == 0, counts
    assert counts['silent_keep'] > 300 and counts['silent_switch'] > 300, counts
