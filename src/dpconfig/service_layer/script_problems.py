"""The problem counts of the profile list (F18 R6): how many of a key's scripts Save would refuse to compile.

A script fails as ``compile_service.compile_save_listing`` fails it: the same lines, key flags and
imports. Results are cached by script text, flags and imports, so a state costs one compile per script
that changed since the last one. The compiler splices an import only where its name (``USE_UH``,
``USE_STDLIB``) starts a line, so a script that names neither compiles the same without the imports: it
is cached and compiled without them, and a header edit compiles again only the scripts that use it.
"""

from dataclasses import dataclass
from functools import lru_cache

from dpconfig.domain.dp_constants import STDLIB_SOURCE_TAG_NO_SPACE, USER_HEADER_SOURCE_TAG_NO_SPACE
from dpconfig.domain.duck_objs import dp_global_settings, dp_key
from dpconfig.domain.script_text import is_blank_script
from dpconfig.service_layer.compile_service import ImportDict, build_import_dict, compile_save_listing


__all__ = ['Imports', 'key_problems']

_IMPORT_NAMES = (USER_HEADER_SOURCE_TAG_NO_SPACE, STDLIB_SOURCE_TAG_NO_SPACE)
# Two scripts per key, 20 keys and 6 encoder actions per profile, a few dozen profiles, with room for edits.
_CACHED_SCRIPTS = 8192


@dataclass(frozen=True)
class Imports:
    """What a script can import: the user header's and the stdlib's lines."""

    header: tuple[str, ...]
    stdlib: tuple[str, ...]

    @classmethod
    def of(cls, settings: dp_global_settings) -> 'Imports':
        return cls(header=tuple(settings.user_header_line_list), stdlib=tuple(settings.stdlib_line_list))


@dataclass(frozen=True)
class _Flags:
    allow_abort: bool
    dont_repeat: bool


def key_problems(key: dp_key, imports: Imports) -> int:
    """How many of ``key``'s scripts fail to compile: the press script always, the release script unless blank (B5)."""
    scripts = [key.script] if is_blank_script(key.script_on_release) else [key.script, key.script_on_release]
    flags = _Flags(allow_abort=bool(key.allow_abort), dont_repeat=bool(key.dont_repeat))
    return sum(_fails(script, flags, imports if _names_an_import(script) else None) for script in scripts)


def _names_an_import(script: str) -> bool:
    return any(name in script for name in _IMPORT_NAMES)


@lru_cache(maxsize=_CACHED_SCRIPTS)
def _fails(script: str, flags: _Flags, imports: Imports | None) -> bool:
    return compile_save_listing(script, flags, _import_dict(imports)).is_success is False


@lru_cache(maxsize=2)
def _import_dict(imports: Imports | None) -> ImportDict:
    if imports is None:
        return {}
    return build_import_dict(dp_global_settings(list(imports.header), list(imports.stdlib)))
