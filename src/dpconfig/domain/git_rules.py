import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import dsvm_common

from dpconfig.domain.domain_errors import GitError
from dpconfig.domain.profile_names import folder_key, trim_name
from dpconfig.domain.sync_plan import is_protected


__all__ = [
    'MIN_GIT_VERSION',
    'GitRepoKind',
    'GitStatus',
    'ParsedPorcelain',
    'ScriptScan',
    'StringHit',
    'format_partially_staged',
    'format_password_warning',
    'incoming_may_change_layout',
    'incoming_profile_deletes',
    'incoming_protected_hits',
    'is_ignored_build_output',
    'is_script_path',
    'merge_gitignore',
    'parse_git_version',
    'parse_name_status',
    'parse_porcelain_v2',
    'profile_folder_name',
    'scan_script_blobs',
    'stageable_paths',
]

MIN_GIT_VERSION = (2, 26, 0)
_GIT_VERSION_RE = re.compile(r'git version (\d+)\.(\d+)(?:\.(\d+))?')


def parse_git_version(output: str) -> tuple[int, int, int] | None:
    match = _GIT_VERSION_RE.search(output)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)


class GitRepoKind(StrEnum):
    UNAVAILABLE = 'unavailable'
    NOT_REPO = 'not_repo'
    REPO = 'repo'
    ERROR = 'error'


@dataclass(frozen=True)
class GitStatus:
    kind: GitRepoKind
    repo_root: str | None = None
    branch: str | None = None
    detached: bool = False
    unborn: bool = False
    upstream: str | None = None
    ahead: int = 0
    behind: int = 0
    changed_files: tuple[str, ...] = ()
    has_conflicts: bool = False
    last_commit: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class StringHit:
    path: str
    line_number: int
    command: str


@dataclass(frozen=True)
class ScriptScan:
    hits: tuple[StringHit, ...]
    unreadable: tuple[str, ...]

    @property
    def needs_warning(self) -> bool:
        return bool(self.hits or self.unreadable)


@dataclass(frozen=True)
class ParsedPorcelain:
    branch: str | None
    detached: bool
    unborn: bool
    upstream: str | None
    ahead: int
    behind: int
    changed_files: tuple[str, ...]
    has_conflicts: bool
    partially_staged: tuple[str, ...] = ()
    worktree_changed: tuple[str, ...] = ()
    upstream_missing: bool = False
    untracked_files: tuple[str, ...] = ()
    stat_check_paths: tuple[str, ...] = ()
    stat_only_paths: tuple[str, ...] = ()


def is_ignored_build_output(rel_path: str) -> bool:
    name = rel_path.replace('\\', '/').rsplit('/', 1)[-1].lower()
    return name.endswith('.dsb') or name == 'state_dpp.sps'


def is_script_path(rel_path: str) -> bool:
    name = rel_path.replace('\\', '/').rsplit('/', 1)[-1].lower()
    return name == 'user_header.txt' or (name.startswith('key') and name.endswith('.txt'))


def stageable_paths(paths: Sequence[str]) -> tuple[str, ...]:
    return tuple(sorted({path.replace('\\', '/') for path in paths if not is_ignored_build_output(path)}))


def merge_gitignore(existing: str | None) -> str:
    text = (existing or '').replace('\r\n', '\n').replace('\r', '\n')
    lines = text.split('\n')
    if text and not text.endswith('\n'):
        text += '\n'
    return text + ''.join(rule + '\n' for rule in ('*.dsb', 'state_dpp.sps') if rule not in lines)


_PASSWORD_WORDS = frozenset(
    {
        dsvm_common.kw_STRING,
        dsvm_common.kw_STRINGLN,
        dsvm_common.kw_STRING_BLOCK,
        dsvm_common.kw_STRINGLN_BLOCK,
        dsvm_common.kw_DEFINE,
        dsvm_common.kw_HIDTX,
        dsvm_common.kw_PUTS,
        'STRING_DELAY',
        'STRINGLN_DELAY',
        'USE_UH',
    }
)
_SHIFT_MODIFIER_CODES = frozenset({dsvm_common.KEY_LEFT_SHIFT, dsvm_common.KEY_RIGHT_SHIFT})
_PRINTABLE_SPECIAL_CODES = frozenset(
    {
        *range(dsvm_common.KEY_KPSLASH, dsvm_common.KEY_KPDOT + 1),
        dsvm_common.KEY_KPEQUAL,
        dsvm_common.KEY_KPJPCOMMA,
        dsvm_common.KEY_RO,
        dsvm_common.KEY_YEN,
    }
) - {dsvm_common.KEY_KPENTER}
_PRINTABLE_KEY_NAMES = frozenset(
    name
    for name, (code, kind) in dsvm_common.ds_hid_keyname_dict.items()
    if kind == dsvm_common.KEY_TYPE_CHAR or (kind == dsvm_common.KEY_TYPE_SPECIAL and code in _PRINTABLE_SPECIAL_CODES)
)
_COMMAND_MODIFIER_NAMES = frozenset(
    name
    for name, (code, kind) in dsvm_common.ds_hid_keyname_dict.items()
    if kind == dsvm_common.KEY_TYPE_MODIFIER and code not in _SHIFT_MODIFIER_CODES
)
_HID_KEY_NAMES = frozenset(dsvm_common.ds_hid_keyname_dict)
_REPEATABLE_BLOCKS = frozenset({dsvm_common.kw_WHILE, dsvm_common.kw_FUN, dsvm_common.kw_FUNCTION})
_PRINTABLE_KEY_THRESHOLD = 3
_WORD_RE = re.compile(r'[A-Za-z0-9_]+')
_KEYDOWN_CALL_RE = re.compile(r'\bKEYDOWN\s*\(([^)]*)\)', re.IGNORECASE)


def _line_hit(line: str) -> str | None:
    for word in _WORD_RE.findall(line):
        upper = word.upper()
        if upper in _PASSWORD_WORDS:
            return upper
    return None


def _is_printable_token(token: str) -> bool:
    if token.upper() in _PRINTABLE_KEY_NAMES:
        return True
    return len(token) == 1 and (
        token.lower() in dsvm_common.valid_combo_chars or (token.isprintable() and not token.isspace())
    )


def _keydown_call_presses(code: str) -> int:
    total = 0
    for match in _KEYDOWN_CALL_RE.finditer(code):
        arg = match.group(1).strip()
        if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in {"'", '"'}:
            total += int(_is_printable_token(arg[1:-1]))
        else:
            total += _PRINTABLE_KEY_THRESHOLD
    return total


def _printable_key_presses(code: str, tokens: Sequence[str]) -> int:
    call_presses = _keydown_call_presses(code)
    if call_presses:
        return call_presses
    index = 0
    while index < len(tokens) and tokens[index].upper() == dsvm_common.kw_INJECT_MOD:
        index += 1
    active = tokens[index:]
    if not active:
        return 0
    head = active[0].upper()
    if head == dsvm_common.kw_KEYDOWN:
        return int(len(active) >= 2 and _is_printable_token(active[1]))
    if head not in _HID_KEY_NAMES:
        return 0
    if any(token.upper() in _COMMAND_MODIFIER_NAMES for token in active):
        return 0
    return sum(1 for token in active if _is_printable_token(token))


def _repeat_extra(tokens: Sequence[str], last_presses: int) -> int:
    if last_presses <= 0:
        return 0
    if len(tokens) >= 2:
        try:
            return max(0, int(tokens[1])) * last_presses
        except ValueError:
            return _PRINTABLE_KEY_THRESHOLD
    return _PRINTABLE_KEY_THRESHOLD


def _script_hits(path: str, text: str) -> Iterator[StringHit]:
    printable_count = 0
    first_printable_line: int | None = None
    last_line_presses = 0
    has_repeatable_block = False
    for number, line in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        command = _line_hit(line)
        if command is not None:
            yield StringHit(path, number, command)
        code = line.partition(dsvm_common.kw_C_COMMENT)[0].strip()
        if not code:
            continue
        tokens = code.split()
        head = tokens[0].upper()
        if head == dsvm_common.kw_REM:
            continue
        if head in _REPEATABLE_BLOCKS:
            has_repeatable_block = True
        if head == dsvm_common.kw_REPEAT:
            printable_count += _repeat_extra(tokens, last_line_presses)
            continue
        presses = _printable_key_presses(code, tokens)
        last_line_presses = presses
        if presses:
            printable_count += presses
            if first_printable_line is None:
                first_printable_line = number
    if first_printable_line is not None and (printable_count >= _PRINTABLE_KEY_THRESHOLD or has_repeatable_block):
        yield StringHit(path, first_printable_line, 'KEY_SEQUENCE')


def scan_script_blobs(files: Mapping[str, bytes]) -> ScriptScan:
    hits: list[StringHit] = []
    unreadable: list[str] = []
    for path, raw in sorted(files.items()):
        if not is_script_path(path):
            continue
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            unreadable.append(path)
            text = raw.decode('utf-8', errors='replace')
        else:
            if '\x00' in text:
                unreadable.append(path)
        hits.extend(_script_hits(path, text))
    return ScriptScan(tuple(hits), tuple(unreadable))


def format_partially_staged(paths: Sequence[str], limit: int = 12) -> str:
    listed = '\n'.join(paths[:limit])
    more = f'\nAnd {len(paths) - limit} more.' if len(paths) > limit else ''
    return (
        'Some files are partially staged in Git (staged version differs from working copy):\n\n'
        f'{listed}{more}\n\nCommit or unstage them in Git first.'
    )


def format_password_warning(hits: Sequence[StringHit], limit: int = 12, unreadable: Sequence[str] = ()) -> str:
    lines = [
        (
            'These scripts type text, press printable keys, define macros, import the user header, '
            'or could not be decoded cleanly. Check for passwords before committing. '
            'Anyone with access to the repository can read them in Git history.'
        ),
        '',
    ]
    items = [
        *(f'{hit.path}:{hit.line_number}  {hit.command}' for hit in hits),
        *(f'{p}  (unreadable UTF-8)' for p in unreadable),
    ]
    lines.extend(items[:limit])
    if len(items) > limit:
        lines.append(f'And {len(items) - limit} more.')
    return '\n'.join(lines)


def _classify_tracked(xy: str, path: str, partial: set[str], staged_deleted: set[str], worktree: list[str]) -> None:
    if '.' not in xy:
        partial.add(path)
    elif xy == 'D.' and not is_ignored_build_output(path):
        staged_deleted.add(path.replace('\\', '/').casefold())
    if xy[1] != '.' and not is_ignored_build_output(path):
        worktree.append(path)


def _porcelain_paths(
    output: str, unchanged_worktree: Collection[str] = ()
) -> tuple[
    dict[str, str], list[str], bool, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]
]:
    nul = '\0' in output
    records = iter(output.split('\0') if nul else output.splitlines())
    unchanged = {p.replace('\\', '/') for p in unchanged_worktree}
    headers: dict[str, str] = {}
    paths: list[str] = []
    worktree: list[str] = []
    partial: set[str] = set()
    staged_deleted: set[str] = set()
    untracked: list[str] = []
    stat_check: list[str] = []
    stat_only: list[str] = []
    conflicts = False
    for line in records:
        tag, _, body = line.partition(' ')
        if tag == '#':
            name, _, value = body.partition(' ')
            headers[name] = value
        elif tag == '?' and not is_ignored_build_output(body):
            paths.append(body)
            worktree.append(body)
            untracked.append(body)
        elif tag == '1':
            fields = line.split(' ', 8)
            xy, sub, mode_index, mode_worktree, path = fields[1], fields[2], fields[4], fields[5], fields[8]
            norm_path = path.replace('\\', '/')
            if sub == 'N...' and xy[1] == 'M' and mode_index == mode_worktree:
                stat_check.append(norm_path)
                if norm_path in unchanged:
                    if xy == '.M':
                        stat_only.append(norm_path)
                        continue
                    xy = f'{xy[0]}.'
            if not is_ignored_build_output(path):
                paths.append(path)
            _classify_tracked(xy, path, partial, staged_deleted, worktree)
        elif tag == 'u':
            conflicts = True
            paths.append(line.split(' ', 10)[-1])
    partial.update(path for path in untracked if path.replace('\\', '/').casefold() in staged_deleted)
    norm_partial = tuple(sorted(p.replace('\\', '/') for p in partial))
    norm_worktree = tuple(sorted({p.replace('\\', '/') for p in worktree}))
    norm_untracked = tuple(sorted({p.replace('\\', '/') for p in untracked}))
    return (
        headers,
        paths,
        conflicts,
        norm_partial,
        norm_worktree,
        norm_untracked,
        tuple(sorted(set(stat_check))),
        tuple(sorted(set(stat_only))),
    )


def parse_porcelain_v2(output: str, *, unchanged_worktree: Collection[str] = ()) -> ParsedPorcelain:
    """Accept the NUL-delimited form used on disk and the line-oriented form."""
    headers, paths, conflicts, partial, worktree, untracked, stat_check, stat_only = _porcelain_paths(
        output, unchanged_worktree
    )
    head = headers.get('branch.head')
    detached = head == '(detached)'
    unborn = headers.get('branch.oid') == '(initial)'
    upstream = headers.get('branch.upstream')
    ahead, behind = headers.get('branch.ab', '+0 -0').split()
    normalized = tuple(sorted({path.replace('\\', '/') for path in paths}))
    return ParsedPorcelain(
        None if detached else head,
        detached,
        unborn,
        upstream,
        int(ahead),
        -int(behind),
        normalized,
        conflicts,
        partial,
        worktree,
        bool(upstream) and 'branch.ab' not in headers and not unborn,
        untracked,
        stat_check,
        stat_only,
    )


def parse_name_status(output: str) -> tuple[tuple[str, str], ...]:
    changes: list[tuple[str, str]] = []
    if '\0' in output:
        fields = iter(output.rstrip('\0').split('\0'))
    else:
        fields = (field for line in output.splitlines() if line for field in line.split('\t'))
    for code in fields:
        path = next(fields, None)
        if not code or not path:
            raise GitError('Cannot read the incoming Git changes.')
        if code.startswith(('R', 'C')):
            destination = next(fields, None)
            if not destination:
                raise GitError('Cannot read the incoming Git rename.')
            if code.startswith('R'):
                changes.append(('D', path))
            changes.append(('A', destination))
        else:
            changes.append((code[0], path))
    return tuple(changes)


def _folder_match_key(name: str) -> str:
    return trim_name(name).casefold()


def _strip_scope(path: str, scope_prefix: str) -> str | None:
    if not scope_prefix:
        return path
    if path.startswith(scope_prefix):
        return path[len(scope_prefix) :]
    if len(path) >= len(scope_prefix) and path[: len(scope_prefix)].casefold() == scope_prefix.casefold():
        return path[len(scope_prefix) :]
    return None


def profile_folder_name(folder: str) -> str | None:
    if not folder.lower().startswith('profile') or '_' not in folder:
        return None
    prefix, _, rest = folder.partition('_')
    if not rest:
        return None
    digits = prefix[len('profile') :]
    if digits:
        if not digits[0].isnumeric():
            return None
        try:
            int(digits)
        except ValueError:
            return None
    return rest


def incoming_profile_deletes(
    changes: Sequence[tuple[str, str]],
    disk_profile_folders: Collection[str],
    scope_prefix: str,
    target_profile_folders: Collection[str] | None = None,
) -> tuple[str, ...]:
    deleted_configs: set[str] = set()
    added_configs: set[str] = set()
    folders_with_deletes: set[str] = set()
    for code, path in changes:
        if code not in {'D', 'A'}:
            continue
        scoped = _strip_scope(path, scope_prefix)
        if scoped is None:
            continue
        folder, sep, filename = scoped.partition('/')
        if not sep:
            continue
        key = _folder_match_key(folder)
        if code == 'D':
            folders_with_deletes.add(key)
        if filename.lower() == 'config.txt':
            (deleted_configs if code == 'D' else added_configs).add(key)
    removed = deleted_configs - added_configs
    if target_profile_folders is not None:
        target_keys = {_folder_match_key(folder) for folder in target_profile_folders}
        removed |= folders_with_deletes - target_keys
    matched = [
        name
        for folder in disk_profile_folders
        if _folder_match_key(folder) in removed and (name := profile_folder_name(folder)) is not None
    ]
    return tuple(sorted(set(matched)))


_KEY_SCRIPT_RE = re.compile(r'key(\d+)(?:-release)?\.txt')


def incoming_may_change_layout(
    changes: Sequence[tuple[str, str]],
    scope_prefix: str,
    loaded_profile_names: Collection[str] = (),
    target_profile_folders: Collection[str] | None = None,
) -> bool:
    """True when incoming changes may alter the 2020/Pro key layout of the open profile folder."""
    loaded_keys = {folder_key(name) for name in loaded_profile_names}
    for code, path in changes:
        scoped = _strip_scope(path, scope_prefix)
        if scoped is None:
            continue
        if '/' not in scoped:
            if scoped.lower() == 'profile_info.txt':
                if target_profile_folders is None:
                    return True
                if any(
                    (name := profile_folder_name(folder)) is not None and folder_key(name) not in loaded_keys
                    for folder in target_profile_folders
                ):
                    return True
            continue
        folder, _, filename = scoped.partition('/')
        if '/' in filename or profile_folder_name(folder) is None:
            continue
        lower_name = filename.lower()
        if lower_name == 'config.txt' and code != 'D':
            return True
        if (match := _KEY_SCRIPT_RE.fullmatch(lower_name)) is not None and int(match.group(1)) >= 4:
            return True
    return False


def incoming_protected_hits(
    changes: Sequence[tuple[str, str]], protected: Collection[str], scope_prefix: str
) -> tuple[str, ...]:
    folded_protected = tuple(item.replace('\\', '/').casefold() for item in protected)
    relative = {scoped for _, path in changes if (scoped := _strip_scope(path, scope_prefix)) is not None}
    return tuple(
        sorted(path for path in relative if is_protected(path.replace('\\', '/').casefold(), folded_protected))
    )
