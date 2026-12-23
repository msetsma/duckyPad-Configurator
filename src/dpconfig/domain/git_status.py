"""What the Git card knows of a profile folder's repository, from the text Git prints (F5, dpc-x91)."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


__all__ = [
    'GitStatus',
    'is_script',
    'listed',
    'parse_status',
    'parse_url',
    'typed_text_lines',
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
_MAX_LISTED = 10
_PATH_FIELD = {'1': 8, 'u': 10}  # the field of a "git status --porcelain=v2" record that holds the path


@dataclass(frozen=True)
class GitStatus:
    """One look at the repository; ``changed`` holds paths from ``root``, only those in the profile folder.

    ``upstream`` is the remote branch only while Git can compare with it; ``remote`` is where a push goes:
    a remote's name, or a URL when the config gives one; ``remote_urls`` holds every address of it.
    ``staged`` is whether the index differs from the last commit; ``staged_only`` holds the paths whose staged version
    differs from the file too, also when only in line endings.
    ``head`` is the full id of the commit checked out, empty before the first one.
    """

    root: str
    branch: str | None = None
    upstream: str | None = None
    ahead: int = 0
    behind: int = 0
    changed: tuple[str, ...] = ()
    staged: bool = False
    staged_only: tuple[str, ...] = ()
    conflicts: bool = False
    has_commits: bool = True
    head: str = ''
    last_commit: str | None = None
    remote: str | None = None
    remote_urls: tuple[str, ...] = ()


def parse_status(output: str, root: str) -> GitStatus:
    """``git status --porcelain=v2 --branch --no-renames -z`` as a ``GitStatus``; a detached HEAD has no branch.

    There are no counts when the remote branch does not exist (a clone of an empty repository, a deleted branch).
    """
    headers: dict[str, str] = {}
    changed: list[str] = []
    staged_only: list[str] = []
    conflicts = staged = False
    for record in output.split('\0'):
        tag, _, rest = record.partition(' ')
        if tag == '#':
            name, _, value = rest.partition(' ')
            headers[name] = value
        elif tag == '?':
            changed.append(rest)
        elif tag in _PATH_FIELD:
            path = record.split(' ', _PATH_FIELD[tag])[-1]
            changed.append(path)
            staged = staged or not rest.startswith('.')
            if tag == '1' and '.' not in rest[:2]:  # "XY": staged against the commit, the file against staged
                staged_only.append(path)
            conflicts = conflicts or tag == 'u'
    branch = headers.get('branch.head')
    has_commits = headers.get('branch.oid') != '(initial)'
    counts = headers.get('branch.ab')
    ahead, behind = (counts or '+0 -0').split()
    return GitStatus(
        root=root,
        branch=None if branch == '(detached)' else branch,
        upstream=headers.get('branch.upstream') if counts else None,
        ahead=abs(int(ahead)),
        behind=abs(int(behind)),
        changed=tuple(sorted(changed)),
        staged=staged,
        staged_only=tuple(sorted(staged_only)),
        conflicts=conflicts,
        has_commits=has_commits,
        head=headers.get('branch.oid', '') if has_commits else '',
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


def listed(lines: Sequence[str]) -> str:
    """The first lines, one per row, then how many are left."""
    more = len(lines) - _MAX_LISTED
    return '\n'.join((*lines[:_MAX_LISTED], *((f'and {more} more',) if more > 0 else ())))


def with_ignores(text: str) -> str:
    """The ``.gitignore`` text with ``IGNORES`` added."""
    missing = [rule for rule in IGNORES if rule not in text.splitlines()]
    start = f'{text}\n' if text and not text.endswith('\n') else text
    return start + ''.join(f'{rule}\n' for rule in missing)
