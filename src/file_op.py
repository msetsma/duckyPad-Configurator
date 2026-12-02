"""One planned sync step (make folder, remove folder, copy file, delete file), step L1b.

``DpFileOp`` was ``shared.dp_file_op``; its ``str()`` still starts ``dp_file_op(``.
The planner (``sync_plan``) fills it field by field, so it stays a mutable plain
class; equality and the hash cover the six op fields.
"""

__all__ = ['DpFileOp']


class DpFileOp:
    """A sync step: ``action`` plus source / destination (parent, path) and ``local_dir``."""

    def __str__(self) -> str:
        return (
            f'dp_file_op(\n'
            f'  action={self.action},\n'
            f'  local_dir={self.local_dir},\n'
            f'  source_parent={self.source_parent},\n'
            f'  source_path={self.source_path},\n'
            f'  destination_parent={self.destination_parent},\n'
            f'  destination_path={self.destination_path}\n'
            f')'
        )

    def __init__(self) -> None:
        self.mkdir = 'mkdir'
        self.rmdir = 'rmdir'
        self.copy_file = 'cpf'
        self.delete_file = 'rmf'
        self.action = None
        self.source_parent = None
        self.source_path = None
        self.destination_parent = None
        self.destination_path = None
        self.local_dir = None

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DpFileOp):
            return NotImplemented
        return (
            self.action == other.action
            and self.source_parent == other.source_parent
            and self.source_path == other.source_path
            and self.destination_parent == other.destination_parent
            and self.destination_path == other.destination_path
            and self.local_dir == other.local_dir
        )

    def __hash__(self) -> int:
        return hash(
            (
                self.action,
                self.source_parent,
                self.source_path,
                self.destination_parent,
                self.destination_path,
                self.local_dir,
            )
        )
