"""What the Git card knows of a profile folder's repository, from the text Git prints (F5, dpc-x91)."""

import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass


__all__ = [
    'GitStatus',
    'is_script',
    'listed',
    'parse_patch',
    'parse_status',
    'parse_url',
    'typed_text_lines',
    'unseen_text_lines',
    'with_ignores',
    'without_secrets',
]

IGNORES = ('*.dsb', 'state_dpp.sps')  # Save compiles these again, so a new repository leaves them out
_GITHUB = re.compile(r'(?:^|[@/])github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/*$', re.IGNORECASE)
_URL_LOGIN = re.compile(r"://[^\s'\"]*@")  # a password can hold a bare "/"
_URL_QUERY = re.compile(r"(://[^\s'\"?#]*)[?#][^\s'\"]*")
_URL_TOKEN = re.compile(r"([?&#][\w-]*(?:token|secret|password|key|sig|signature)=)[^&\s'\"]*", re.IGNORECASE)
_SCRIPT = re.compile(r'(?:key\d+(?:-release)?|user_header)\.txt$', re.IGNORECASE)
_TYPES_TEXT = re.compile(r'\s*(?:STRING|DEFINE)', re.IGNORECASE)
_OPENS_BLOCK = re.compile(r'\s*STRING(?:LN)?_BLOCK\b', re.IGNORECASE)
_ENDS_BLOCK = re.compile(r'\s*END_STRING(?:LN)?\b', re.IGNORECASE)
_PATCH_PATH = re.compile(r'^\+\+\+ "?b/(.*?)"?\t?$', re.MULTILINE)
_NOT_ASCII = re.compile(r'[^\x00-\x7f]+')
_MAX_LISTED = 10
_PATH_FIELD = {'1': 8, 'u': 10}  # the field of a "git status --porcelain=v2" record that holds the path


@dataclass(frozen=True)
class GitStatus:
    """One look at the repository; ``changed`` holds paths from ``root``, only those in the profile folder.

    ``upstream`` is the remote branch only while Git can compare with it; ``remote`` is where a push goes:
    a remote's name, or a URL when the config gives one; ``remote_urls`` holds every address of it.
    ``head`` is the id of the commit checked out, None before the first one.
    """

    root: str
    head: str | None = None
    branch: str | None = None
    upstream: str | None = None
    ahead: int = 0
    behind: int = 0
    changed: tuple[str, ...] = ()
    conflicts: bool = False
    last_commit: str | None = None
    remote: str | None = None
    remote_urls: tuple[str, ...] = ()


def parse_status(output: str, root: str, differing: Collection[str]) -> GitStatus:
    """``git status --porcelain=v2 --branch --no-renames -z`` as a ``GitStatus``; a detached HEAD has no branch.

    ``differing`` holds the files whose content is not the staged one: Git also calls a file modified when only its size
    on disk changed, as with LF in place of the CRLF of ``core.autocrlf`` (dpc-f0q).
    There are no counts when the remote branch does not exist (a clone of an empty repository, a deleted branch).
    """
    headers: dict[str, str] = {}
    changed: list[str] = []
    conflicts = False
    for record in output.split('\0'):
        tag, _, rest = record.partition(' ')
        if tag == '#':
            name, _, value = rest.partition(' ')
            headers[name] = value
        elif tag == '?':
            changed.append(rest)
        elif tag in _PATH_FIELD:
            path = record.split(' ', _PATH_FIELD[tag])[-1]
            if not rest.startswith('.M ') or path in differing:
                changed.append(path)
            conflicts = conflicts or tag == 'u'
    branch = headers.get('branch.head')
    counts = headers.get('branch.ab')
    head = headers.get('branch.oid')
    ahead, behind = (counts or '+0 -0').split()
    return GitStatus(
        root=root,
        head=None if head == '(initial)' else head,
        branch=None if branch == '(detached)' else branch,
        upstream=headers.get('branch.upstream') if counts else None,
        ahead=abs(int(ahead)),
        behind=abs(int(behind)),
        changed=tuple(sorted(changed)),
        conflicts=conflicts,
    )


def without_secrets(text: str) -> str:
    """``text`` without the login and the token of every URL in it; the rest of a sign-in link must keep working."""
    return _URL_TOKEN.sub(r'\1...', _URL_LOGIN.sub('://', text))


def parse_url(url: str) -> tuple[str, bool]:
    """A remote's short name and whether it is on GitHub: ``owner/repo``, else its last part.

    Never the whole URL, which can hold a token.
    """
    url = _URL_QUERY.sub(r'\1', _URL_LOGIN.sub('://', url))
    github = _GITHUB.search(url)
    if github:
        return github.group(1), True
    return re.split(r'[/\\:]', url.rstrip('/\\'))[-1].removesuffix('.git'), False


def is_script(path: str) -> bool:
    """A key script or the user header: the files that can hold a typed password."""
    return _SCRIPT.match(path.rsplit('/', 1)[-1]) is not None


def typed_text_lines(scripts: Mapping[str, str]) -> tuple[str, ...]:
    """``path, line N`` of each line that types or defines text; the text itself is never shown."""
    return tuple(
        f'{path}, line {number}'
        for path, text in sorted(scripts.items())
        for number, line in enumerate(text.splitlines(), 1)
        if _TYPES_TEXT.match(line)
    )


def parse_patch(patch: str) -> tuple[tuple[str, ...], Mapping[str, str]]:
    """The old text of each file in a patch that shows whole files, and the new text by path."""
    before: list[str] = []
    after: dict[str, str] = {}
    for part in re.split(r'^diff --git ', patch, flags=re.MULTILINE)[1:]:
        header, _, body = part.partition('\n@@ ')
        lines = body.split('\n')[1:]
        before.append('\n'.join(line[1:] for line in lines if line.startswith((' ', '-'))))
        path = _PATCH_PATH.search(header)
        if path:  # a deleted file has none
            name = re.sub(r'\\(["\\])', r'\1', path.group(1))  # Git escapes a quote and a backslash
            after[name] = '\n'.join(line[1:] for line in lines if line.startswith((' ', '+')))
    return tuple(before), after


def _typed(text: str) -> Iterator[tuple[int, str]]:
    """The number and text of each line that types or defines text, with the lines inside a ``STRING_BLOCK``."""
    in_block = False
    for number, line in enumerate(text.splitlines(), 1):
        if in_block and _ENDS_BLOCK.match(line):
            in_block = False
        elif line.strip() and (in_block or _TYPES_TEXT.match(line)):
            # An old script's letters read differently from disk and from Git, so they must not count.
            yield number, _NOT_ASCII.sub('?', line.strip())
            in_block = in_block or _OPENS_BLOCK.match(line) is not None


def unseen_text_lines(scripts: Mapping[str, str], known: Iterable[str]) -> tuple[str, ...]:
    """``path, line N`` of each line whose typed text is in none of the ``known`` scripts, wherever it stands there."""
    seen = {line for text in known for _number, line in _typed(text)}
    return tuple(
        f'{path}, line {number}'
        for path, text in sorted(scripts.items())
        for number, line in _typed(text)
        if line not in seen
    )


def listed(lines: Sequence[str]) -> str:
    """The first lines, one per row, then how many are left."""
    more = len(lines) - _MAX_LISTED
    return '\n'.join((*lines[:_MAX_LISTED], *((f'and {more} more',) if more > 0 else ())))


def with_ignores(text: str) -> str:
    """The ``.gitignore`` text with ``IGNORES`` added."""
    missing = [rule for rule in IGNORES if rule not in text.splitlines()]
    start = f'{text}\n' if text and not text.endswith('\n') else text
    return start + ''.join(f'{rule}\n' for rule in missing)
