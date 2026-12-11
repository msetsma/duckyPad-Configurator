"""The problem counts of the profile list (F18 R6): how many of a key's scripts Save would refuse to compile.

A script fails as ``compile_service.compile_save_listing`` fails it: the same lines, key flags and
imports. Results are cached by script text, flags and the imports the script names. The compiler
splices an import only where its name (``USE_UH``, ``USE_STDLIB``) starts a line, and it splices one
level only, so a script compiles the same with only the imports it names: a header edit compiles again
only the scripts that name ``USE_UH`` (B202).

``key_problems`` compiles what the cache lacks; ``known_key_problems`` never compiles, and
``check_some`` fills the cache a time slice at a time, so a large tree is checked between commands
instead of in one stall (B202), a row (a profile's keys) after the other, from where the last slice stopped (B206).
"""

import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache

from dpconfig.domain.dp_constants import (
    MAX_KEY_COUNT,
    MAX_PROFILE_COUNT,
    STDLIB_SOURCE_TAG_NO_SPACE,
    USER_HEADER_SOURCE_TAG_NO_SPACE,
)
from dpconfig.domain.duck_objs import dp_global_settings, dp_key
from dpconfig.domain.script_text import is_blank_script
from dpconfig.service_layer.compile_service import ImportDict, build_import_dict, compile_save_listing


__all__ = ['Checked', 'Imports', 'check_some', 'key_problems', 'known_key_problems']

# Two scripts per key in the largest tree, twice over for the edits since: the whole tree stays cached.
_CACHED_SCRIPTS = 2 * MAX_PROFILE_COUNT * MAX_KEY_COUNT * 2
# The import dicts one tree uses at once: none, the header's, the stdlib's, both.
_CACHED_IMPORT_DICTS = 4


@dataclass(frozen=True)
class Imports:
    """What a script can import: the user header's and the stdlib's lines."""

    header: tuple[str, ...]
    stdlib: tuple[str, ...]

    @classmethod
    def of(cls, settings: dp_global_settings) -> 'Imports':
        return cls(header=tuple(settings.user_header_line_list), stdlib=tuple(settings.stdlib_line_list))

    def named_in(self, script: str) -> 'Imports':
        """The imports ``script`` can splice: those whose name it holds, the others empty."""
        return Imports(
            header=self.header if USER_HEADER_SOURCE_TAG_NO_SPACE in script else (),
            stdlib=self.stdlib if STDLIB_SOURCE_TAG_NO_SPACE in script else (),
        )


@dataclass(frozen=True)
class _Flags:
    allow_abort: bool
    dont_repeat: bool


@dataclass(frozen=True)
class _Check:
    script: str
    flags: _Flags
    imports: Imports


class _Results:
    """Whether each checked script failed, the least recently used dropped past ``size``."""

    def __init__(self, size: int) -> None:
        self._size = size
        self._failed: OrderedDict[_Check, bool] = OrderedDict()

    def get(self, check: _Check) -> bool | None:
        failed = self._failed.get(check)
        if failed is not None:
            self._failed.move_to_end(check)
        return failed

    def get_or_run(self, check: _Check) -> bool:
        failed = self.get(check)
        return self.run(check) if failed is None else failed

    def run(self, check: _Check) -> bool:
        listing = compile_save_listing(check.script, check.flags, _import_dict(check.imports))
        failed = listing.is_success is False
        self._failed[check] = failed
        if len(self._failed) > self._size:
            self._failed.popitem(last=False)
        return failed


_RESULTS = _Results(_CACHED_SCRIPTS)


def _checks(key: dp_key, imports: Imports) -> Iterator[_Check]:
    """The press script always, the release script unless blank (B5)."""
    flags = _Flags(allow_abort=bool(key.allow_abort), dont_repeat=bool(key.dont_repeat))
    scripts = [key.script] if is_blank_script(key.script_on_release) else [key.script, key.script_on_release]
    return (_Check(script, flags, imports.named_in(script)) for script in scripts)


def key_problems(key: dp_key, imports: Imports) -> int:
    """How many of ``key``'s scripts fail to compile; compiles the ones not checked yet."""
    return sum(_RESULTS.get_or_run(check) for check in _checks(key, imports))


def known_key_problems(key: dp_key, imports: Imports) -> int | None:
    """``key_problems`` without compiling: None while a script of ``key`` is not checked yet."""
    results = [_RESULTS.get(check) for check in _checks(key, imports)]
    known = [failed for failed in results if failed is not None]
    return sum(known) if len(known) == len(results) else None


@dataclass(frozen=True)
class Checked:
    """What one ``check_some`` did: scripts ``compiled``, rows ``filled`` in, the row the next call starts at."""

    compiled: int
    filled: int
    resume: int


def _unchecked(row: Iterable[dp_key], imports: Imports) -> list[_Check]:
    """The checks of ``row`` not run yet, each once."""
    return list(dict.fromkeys(check for key in row for check in _checks(key, imports) if _RESULTS.get(check) is None))


def check_some(
    rows: Sequence[Iterable[dp_key]],
    imports: Imports,
    budget_s: float,
    *,
    start: int = 0,
    clock: Callable[[], float] = time.monotonic,
) -> Checked:
    """Compile the scripts of ``rows`` not checked yet, from row ``start`` round to the row before it, for ``budget_s``.

    It stops after the compile that used up the budget, so it compiles at least one script while any is left.
    A row is filled in when it compiled the row's last unchecked script: the row's count went from unknown to
    known. ``resume`` is the row it stopped in, so the next call does not look up the rows before it again (B206);
    going round, it still reaches a row edited behind it.
    """
    begin = clock()
    compiled = filled = 0
    for step in range(len(rows)):
        row = (start + step) % len(rows)
        unchecked = _unchecked(rows[row], imports)
        for done, check in enumerate(unchecked, 1):
            _RESULTS.run(check)
            compiled += 1
            if clock() - begin >= budget_s:
                return Checked(compiled, filled + (done == len(unchecked)), row)
        filled += bool(unchecked)
    return Checked(compiled, filled, start)


@lru_cache(maxsize=_CACHED_IMPORT_DICTS)
def _import_dict(imports: Imports) -> ImportDict:
    return build_import_dict(dp_global_settings(list(imports.header), list(imports.stdlib)))
