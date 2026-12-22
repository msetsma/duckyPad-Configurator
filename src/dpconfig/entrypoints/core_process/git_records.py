"""The Git card's commands and its part of the state (F5, dpc-x91). ``protocol`` re-exports all of it."""

from typing import ClassVar, Literal

from dpconfig.entrypoints.core_process.records import CommandKind, Record


__all__ = ['GitCommit', 'GitInit', 'GitPull', 'GitPush', 'GitRefresh', 'GitView']


class GitView(Record):
    """The open folder's repository; ``repo`` False: it has none. ``error`` is why Git could not tell.

    ``remote_name`` is ``owner/repo`` on GitHub (``on_github``). A detached HEAD has no ``branch``.
    """

    repo: bool
    error: str | None
    branch: str | None
    upstream: str | None
    ahead: int
    behind: int
    changed: int
    conflicts: bool
    last_commit: str | None
    remote_name: str | None
    on_github: bool


class GitInit(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_init'] = 'git_init'


class GitRefresh(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_refresh'] = 'git_refresh'


class GitCommit(Record):
    """Commit every change in the open folder."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_commit'] = 'git_commit'
    message: str


class GitPush(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_push'] = 'git_push'


class GitPull(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_pull'] = 'git_pull'
