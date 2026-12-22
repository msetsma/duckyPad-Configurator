"""Infer 2020 vs Pro key layout after a Git pull by comparing git trees.

Pure domain logic (no file I/O, no subprocesses). Uses the 2020/Pro key slot
tables in ``domain/key_layout.py`` directly so the mapping stays single-source.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from dpconfig.domain import git_rules, profile_codec
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT, profile_info_dot_txt
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, DP24_TO_DP20_LOOKUP_1IDX
from dpconfig.domain.profile_names import folder_key, same_folder


__all__ = [
    'KeySnapshot',
    'LayoutDecision',
    'LayoutVerdict',
    'ProfileSnapshot',
    'TreeSnapshot',
    'build_tree_snapshot',
    'infer_post_pull_layout',
    'needed_config_oids',
    'needed_script_oids',
    'parse_tree_entries',
]

_NAMED_PREFIX = 'profile_'
_LEGACY_PREFIX = 'profile'
_REGULAR_FILE_MODES = frozenset({'100644', '100755'})
_LAYOUT_SENSITIVE_MIN = min(k for k, v in DP24_TO_DP20_LOOKUP_1IDX.items() if k != v) - 1  # 4
_DP20_MAX_1IDX = max(DP24_TO_DP20_LOOKUP_1IDX.values())


class LayoutVerdict(StrEnum):
    KEEP = 'keep'
    SWITCH = 'switch'
    UNCLEAR = 'unclear'


@dataclass(frozen=True)
class KeySnapshot:
    name: str | None = None
    name_line2: str | None = None
    color: profile_codec.Rgb | None = None
    allow_abort: bool = False
    dont_repeat: bool = False
    press: bytes = b''
    release: bytes = b''


@dataclass(frozen=True)
class ProfileSnapshot:
    name: str
    keys: Mapping[int, KeySnapshot]


@dataclass(frozen=True)
class TreeSnapshot:
    profiles: tuple[ProfileSnapshot, ...]
    unreadable: bool = False


@dataclass(frozen=True)
class LayoutDecision:
    verdict: LayoutVerdict
    is_pro: bool | None
    reason: str = ''


def _normalize_bytes(raw: bytes) -> bytes:
    return raw.replace(b'\r\n', b'\n').replace(b'\r', b'\n')


def _decode_text(raw: bytes) -> str | None:
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        try:
            return raw.decode('cp1252')
        except UnicodeDecodeError:
            return None


def parse_tree_entries(ls_tree_output: str, scope_prefix: str) -> dict[str, str]:
    """Parse ``git ls-tree -r -z`` output into ``{scoped_rel_path: blob_oid}`` for regular files."""
    entries: dict[str, str] = {}
    for record in ls_tree_output.split('\0'):
        if not record:
            continue
        meta, sep, path = record.partition('\t')
        if not sep:
            continue
        parts = meta.split()
        if len(parts) < 3 or parts[1] != 'blob' or parts[0] not in _REGULAR_FILE_MODES:
            continue
        scoped = git_rules.strip_scope(path, scope_prefix)
        if scoped is not None:
            entries[scoped] = parts[2]
    return entries


def _lookup_entry(entries: Mapping[str, str], rel_path: str) -> str | None:
    if rel_path in entries:
        return entries[rel_path]
    folded = rel_path.lower()
    for path, oid in entries.items():
        if path.lower() == folded:
            return oid
    return None


def _profile_folders_in_entries(entries: Mapping[str, str]) -> set[str]:
    folders: set[str] = set()
    for path in entries:
        folder, sep, _ = path.partition('/')
        if sep and git_rules.profile_folder_name(folder) is not None:
            folders.add(folder)
    return folders


def _legacy_profile_number(folder_name: str) -> int | None:
    prefix_len = len(_LEGACY_PREFIX)
    if len(folder_name) <= prefix_len or not folder_name.startswith(_LEGACY_PREFIX) or '_' not in folder_name:
        return None
    if not folder_name[prefix_len].isnumeric():
        return None
    try:
        return int(folder_name[prefix_len:].split('_', maxsplit=1)[0])
    except ValueError:
        return None


def _active_profiles(entries: Mapping[str, str], blobs: Mapping[str, bytes]) -> tuple[list[tuple[str, str]], bool]:
    """Resolve ``[(profile_name, folder_name)]`` matching ``profile_reader.build_profile``."""
    folders = _profile_folders_in_entries(entries)
    order_oid = _lookup_entry(entries, profile_info_dot_txt)
    if order_oid is not None:
        raw = blobs.get(order_oid)
        if raw is None:
            return [], True
        text = _decode_text(raw)
        if text is None:
            return [], True
        names = [name for _, name in profile_codec.parse_profile_order(text.splitlines())]
        free = {d for d in folders if d.startswith(_NAMED_PREFIX)}
        matched: dict[str, str] = {name: f'{_NAMED_PREFIX}{name}' for name in names if f'{_NAMED_PREFIX}{name}' in free}
        free -= set(matched.values())
        for name in names:
            folder = None if name in matched else same_folder(f'{_NAMED_PREFIX}{name}', free)
            if folder is not None:
                matched[name] = folder
                free.discard(folder)
        return [(name, matched[name]) for name in names if name in matched], False
    numbered = [(num, d) for d in folders if (num := _legacy_profile_number(d)) is not None]
    ordered = [d for _, d in sorted(numbered, key=lambda item: item[0])][:MAX_PROFILE_COUNT]
    return [(d.split('_', 1)[-1], d) for d in ordered], False


def needed_config_oids(entries: Mapping[str, str]) -> tuple[str, ...]:
    """Blob OIDs for ``profile_info.txt`` and every top-level profile's ``config.txt``."""
    oids: list[str] = []
    if (order_oid := _lookup_entry(entries, profile_info_dot_txt)) is not None:
        oids.append(order_oid)
    for path, oid in entries.items():
        folder, sep, filename = path.partition('/')
        if sep and '/' not in filename and filename.lower() == 'config.txt' and git_rules.profile_folder_name(folder):
            oids.append(oid)
    return tuple(dict.fromkeys(oids))


def _parse_folder_config(
    folder: str, entries: Mapping[str, str], blobs: Mapping[str, bytes]
) -> tuple[profile_codec.ParsedConfig | None, bool]:
    oid = _lookup_entry(entries, f'{folder}/config.txt')
    if oid is None:
        return profile_codec.ParsedConfig(), False
    raw = blobs.get(oid)
    if raw is None:
        return None, True
    text = _decode_text(raw)
    if text is None:
        return None, True
    return profile_codec.parse_config(text.splitlines()), False


def needed_script_oids(entries: Mapping[str, str], blobs: Mapping[str, bytes]) -> tuple[str, ...]:
    """Blob OIDs for press and release scripts of layout-sensitive keys (>= 4) in active profiles."""
    active, unreadable = _active_profiles(entries, blobs)
    if unreadable:
        return ()
    oids: list[str] = []
    for _, folder in active:
        parsed, bad = _parse_folder_config(folder, entries, blobs)
        if bad or parsed is None:
            continue
        for key in parsed.keys.values():
            if key.number < _LAYOUT_SENSITIVE_MIN:
                continue
            oids.extend(
                oid
                for filename in (f'key{key.number}.txt', f'key{key.number}-release.txt')
                if (oid := _lookup_entry(entries, f'{folder}/{filename}')) is not None
            )
    return tuple(dict.fromkeys(oids))


def build_tree_snapshot(entries: Mapping[str, str], blobs: Mapping[str, bytes]) -> TreeSnapshot:
    """Build a ``TreeSnapshot`` of active profiles from parsed ``ls-tree`` entries and fetched blobs."""
    active, unreadable = _active_profiles(entries, blobs)
    if unreadable:
        return TreeSnapshot((), unreadable=True)
    profiles: list[ProfileSnapshot] = []
    for name, folder in active:
        parsed, bad = _parse_folder_config(folder, entries, blobs)
        if bad or parsed is None:
            return TreeSnapshot((), unreadable=True)
        keys: dict[int, KeySnapshot] = {}
        for key in parsed.keys.values():
            press_raw = b''
            release_raw = b''
            if key.number >= _LAYOUT_SENSITIVE_MIN:
                if (p_oid := _lookup_entry(entries, f'{folder}/key{key.number}.txt')) is not None:
                    press_raw = _normalize_bytes(blobs.get(p_oid, b''))
                if (r_oid := _lookup_entry(entries, f'{folder}/key{key.number}-release.txt')) is not None:
                    release_raw = _normalize_bytes(blobs.get(r_oid, b''))
            keys[key.number] = KeySnapshot(
                name=key.name,
                name_line2=key.name_line2,
                color=key.color,
                allow_abort=key.allow_abort,
                dont_repeat=key.dont_repeat,
                press=press_raw,
                release=release_raw,
            )
        profiles.append(ProfileSnapshot(name=name, keys=MappingProxyType(keys)))
    return TreeSnapshot(tuple(profiles), unreadable=False)


def _to_canonical_slot(disk_num: int, *, is_pro: bool) -> int | None:
    if is_pro:
        return disk_num
    mapped = DP20_TO_DP24_LOOKUP_0IDX.get(disk_num - 1)
    return None if mapped is None else mapped + 1


def _canonical_ge4(keys: Mapping[int, KeySnapshot], *, is_pro: bool) -> dict[int, KeySnapshot]:
    result: dict[int, KeySnapshot] = {}
    for num, snap in keys.items():
        if num < _LAYOUT_SENSITIVE_MIN:
            continue
        slot = _to_canonical_slot(num, is_pro=is_pro)
        if slot is not None:
            result[slot] = snap
    return result


def _key_similarity(before: KeySnapshot, after: KeySnapshot) -> int:
    score = 0
    if before.name and before.name == after.name:
        score += 3
    if before.press.strip() and before.press == after.press:
        score += 3
    if before.name_line2 and before.name_line2 == after.name_line2:
        score += 1
    if before.release.strip() and before.release == after.release:
        score += 1
    if before.color is not None and before.color == after.color:
        score += 1
    if score == 0 and before == after:
        return 1
    return score


@dataclass(frozen=True)
class _HypothesisStats:
    matched: int = 0
    score: int = 0
    mismatches: int = 0
    same_slot_edited: int = 0
    slot_mismatches: int = 0

    @property
    def net(self) -> int:
        return self.score - 2 * self.mismatches

    def __add__(self, other: '_HypothesisStats') -> '_HypothesisStats':
        return _HypothesisStats(
            self.matched + other.matched,
            self.score + other.score,
            self.mismatches + other.mismatches,
            self.same_slot_edited + other.same_slot_edited,
            self.slot_mismatches + other.slot_mismatches,
        )


def _score_pair(
    before: ProfileSnapshot, after: ProfileSnapshot, *, old_is_pro: bool, cand_is_pro: bool
) -> _HypothesisStats:
    b_canon = _canonical_ge4(before.keys, is_pro=old_is_pro)
    a_canon = _canonical_ge4(after.keys, is_pro=cand_is_pro)
    matched = score = mismatches = same_slot_edited = slot_mismatches = 0
    for slot in b_canon.keys() | a_canon.keys():
        bk = b_canon.get(slot)
        ak = a_canon.get(slot)
        if bk is not None and ak is not None:
            sim = _key_similarity(bk, ak)
            if sim > 0:
                matched += 1
                score += sim
            else:
                mismatches += 1
                same_slot_edited += 1
        else:
            mismatches += 1
            slot_mismatches += 1
    return _HypothesisStats(matched, score, mismatches, same_slot_edited, slot_mismatches)


def _pair_profiles(
    before: TreeSnapshot, after: TreeSnapshot, *, old_is_pro: bool
) -> list[tuple[ProfileSnapshot, ProfileSnapshot]]:
    after_by_key: dict[str, ProfileSnapshot] = {folder_key(p.name): p for p in after.profiles}
    pairs: list[tuple[ProfileSnapshot, ProfileSnapshot]] = []
    used_after: set[str] = set()
    unmatched_before: list[ProfileSnapshot] = []
    for b_prof in before.profiles:
        key = folder_key(b_prof.name)
        if key in after_by_key and key not in used_after:
            pairs.append((b_prof, after_by_key[key]))
            used_after.add(key)
        else:
            unmatched_before.append(b_prof)
    unmatched_after = [p for p in after.profiles if folder_key(p.name) not in used_after]
    if not unmatched_before or not unmatched_after:
        return pairs
    # Pair renamed profiles by their best match on keys >= 4 across keep/switch.
    candidates: list[tuple[int, int, int]] = []
    for b_idx, b_prof in enumerate(unmatched_before):
        for a_idx, a_prof in enumerate(unmatched_after):
            best = max(
                _score_pair(b_prof, a_prof, old_is_pro=old_is_pro, cand_is_pro=old_is_pro).score,
                _score_pair(b_prof, a_prof, old_is_pro=old_is_pro, cand_is_pro=not old_is_pro).score,
            )
            if best > 0:
                candidates.append((best, b_idx, a_idx))
    candidates.sort(reverse=True)
    matched_b: set[int] = set()
    matched_a: set[int] = set()
    for _, b_idx, a_idx in candidates:
        if b_idx in matched_b or a_idx in matched_a:
            continue
        pairs.append((unmatched_before[b_idx], unmatched_after[a_idx]))
        matched_b.add(b_idx)
        matched_a.add(a_idx)
    return pairs


def _aggregate_evidence(
    pairs: list[tuple[ProfileSnapshot, ProfileSnapshot]], *, old_is_pro: bool
) -> tuple[_HypothesisStats, _HypothesisStats, bool]:
    keep = _HypothesisStats()
    switch = _HypothesisStats()
    profile_keeps = False
    profile_switches = False
    for b_prof, a_prof in pairs:
        p_keep = _score_pair(b_prof, a_prof, old_is_pro=old_is_pro, cand_is_pro=old_is_pro)
        p_switch = _score_pair(b_prof, a_prof, old_is_pro=old_is_pro, cand_is_pro=not old_is_pro)
        keep = keep + p_keep
        switch = switch + p_switch
        if p_keep.matched >= 2 and p_switch.matched == 0:
            profile_keeps = True
        if p_switch.matched >= 2 and p_keep.matched == 0:
            profile_switches = True
    return keep, switch, profile_keeps and profile_switches


def _decide_with_pro_only_keys(keep: _HypothesisStats, switch: _HypothesisStats, *, old_is_pro: bool) -> LayoutDecision:
    if old_is_pro:
        if switch.score > keep.score:
            return LayoutDecision(LayoutVerdict.UNCLEAR, None, 'keys > 15 conflict with Pro->2020 movement')
        return LayoutDecision(LayoutVerdict.KEEP, True, 'keys > 15 confirm Pro layout')
    if keep.matched > 0 and keep.score >= switch.score:
        return LayoutDecision(LayoutVerdict.UNCLEAR, None, 'keys > 15 conflict with 2020 keys staying in place')
    return LayoutDecision(LayoutVerdict.SWITCH, True, 'keys > 15 confirm switch to Pro layout')


def _decide_within_15_keys(keep: _HypothesisStats, switch: _HypothesisStats, *, old_is_pro: bool) -> LayoutDecision:
    clear_keep = (
        keep.matched >= 1
        and keep.net > switch.net
        and keep.matched >= switch.matched
        and (switch.matched == 0 or keep.mismatches == 0 or keep.matched >= switch.matched + 2)
    )
    if clear_keep:
        return LayoutDecision(LayoutVerdict.KEEP, old_is_pro, 'keys stayed on their existing numbers')
    if keep.matched == 0 and switch.matched == 0 and keep.same_slot_edited > 0 and keep.slot_mismatches == 0:
        return LayoutDecision(LayoutVerdict.KEEP, old_is_pro, 'keys edited in place on their existing numbers')
    clear_switch = (
        switch.matched >= 2
        and switch.net > keep.net
        and switch.matched > keep.matched
        and (keep.matched == 0 or switch.mismatches == 0 or switch.matched >= keep.matched + 2)
    )
    if clear_switch:
        return LayoutDecision(LayoutVerdict.SWITCH, not old_is_pro, 'keys moved per 2020/Pro table')
    return LayoutDecision(LayoutVerdict.UNCLEAR, None, 'insufficient or tied layout evidence')


def infer_post_pull_layout(before: TreeSnapshot, after: TreeSnapshot, *, old_is_pro: bool) -> LayoutDecision:
    """Decide whether the post-pull tree keeps ``old_is_pro``, switches layout, or is unclear."""
    after_has_ge4 = any(num >= _LAYOUT_SENSITIVE_MIN for p in after.profiles for num in p.keys)
    if not after.unreadable and not after_has_ge4:
        return LayoutDecision(LayoutVerdict.KEEP, old_is_pro, 'no keys 4 or above after pull')
    if before.unreadable or after.unreadable:
        return LayoutDecision(LayoutVerdict.UNCLEAR, None, 'unreadable profile metadata')
    keep, switch, has_conflict = _aggregate_evidence(
        _pair_profiles(before, after, old_is_pro=old_is_pro), old_is_pro=old_is_pro
    )
    if has_conflict:
        return LayoutDecision(LayoutVerdict.UNCLEAR, None, 'profiles disagree on layout')
    if any(num > _DP20_MAX_1IDX for p in after.profiles for num in p.keys):
        return _decide_with_pro_only_keys(keep, switch, old_is_pro=old_is_pro)
    return _decide_within_15_keys(keep, switch, old_is_pro=old_is_pro)
