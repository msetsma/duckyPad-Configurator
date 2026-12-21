from typing import ClassVar, Literal

from dpconfig.entrypoints.core_process.records import CommandKind, Record


__all__ = ['GitCommit', 'GitInit', 'GitPull', 'GitPush', 'GitRefresh', 'GitSync', 'GitView']


class GitView(Record):
    kind: Literal['unavailable', 'not_repo', 'repo', 'error']
    repo_root: str | None
    branch: str | None
    detached: bool
    unborn: bool
    upstream: str | None
    ahead: int
    behind: int
    dirty_count: int
    has_conflicts: bool
    last_commit: str | None
    error: str | None


class GitInit(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_init'] = 'git_init'


class GitRefresh(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_refresh'] = 'git_refresh'


class GitCommit(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_commit'] = 'git_commit'
    message: str


class GitPull(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_pull'] = 'git_pull'


class GitPush(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_push'] = 'git_push'


class GitSync(Record):
    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['git_sync'] = 'git_sync'
