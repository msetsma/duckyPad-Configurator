"""F12: the checks every task's scorer shares: a reason list, a key's files, and "nothing else changed".

``need`` turns one condition into a failure reason; ``key_files`` names the files Save writes for a key;
``only_changed`` fails every path under the root that differs from the seed beyond the ones a task allows.
"""

from collections.abc import Iterable, Mapping, Set as AbstractSet

from scoring import View, snapshot

from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings, parse_config


__all__ = ['key_files', 'need', 'only_changed']


def need(ok: bool, reason: str) -> list[str]:
    """``[reason]`` unless ``ok``."""
    return [] if ok else [reason]


def key_files(folder: str, numbers: Iterable[int]) -> set[str]:
    """The press and release scripts of each key in ``numbers`` and their ``.dsb`` files, under ``folder``."""
    return {f'{folder}/key{n}{part}' for n in numbers for part in ('.txt', '.dsb', '-release.txt', '-release.dsb')}


def _config(data: bytes | None) -> tuple[ProfileSettings, dict[int, KeyConfig]]:
    parsed = parse_config((data or b'').decode('utf-8').split('\n'))
    return parsed.settings, {k.number: k for k in parsed.keys.values()}


def _config_changes(path: str, before: bytes | None, after: bytes | None, keys: set[int], settings: bool) -> list[str]:
    """What changed in a ``config.txt`` beyond the lines of ``keys`` (and the profile settings, when ``settings``)."""
    settings_before, keys_before = _config(before)
    settings_after, keys_after = _config(after)
    failures = need(settings or settings_before == settings_after, f'{path}: the profile settings changed')
    for number in sorted((set(keys_before) | set(keys_after)) - keys):
        failures += need(keys_before.get(number) == keys_after.get(number), f'{path}: key {number} changed')
    return failures


def only_changed(
    view: View,
    files: AbstractSet[str] = frozenset(),
    folders: tuple[str, ...] = (),
    configs: Mapping[str, set[int]] | None = None,
    *,
    settings: bool = False,
) -> list[str]:
    """Every path under the root is as seeded, except ``files``, anything under ``folders``, and in each
    ``config.txt`` of ``configs`` the lines of the keys it names (and the profile settings, when ``settings``).
    """
    configs = configs or {}
    failures = []
    after = snapshot(view.run.root)
    for path in view.changed(''):
        if path in files or path.startswith(tuple(f'{f}/' for f in folders)) or path in folders:
            continue
        if path in configs:
            failures += _config_changes(path, view.run.root_before.get(path), after.get(path), configs[path], settings)
        else:
            failures.append(f'{path} changed')
    return failures
