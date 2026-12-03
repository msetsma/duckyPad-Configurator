"""One planned sync step (make, remove or rename a folder, copy or delete a file), step L1b.

``DpFileOp`` was ``shared.dp_file_op``; its ``str()`` still starts ``dp_file_op(``.
Since B79 and B80 it is a frozen record with typed fields, and the action names
are ``FileAction``.
"""

from dataclasses import dataclass
from enum import StrEnum


__all__ = ['DpFileOp', 'FileAction']


class FileAction(StrEnum):
    """The action names of a ``DpFileOp``."""

    MKDIR = 'mkdir'
    RMDIR = 'rmdir'
    COPY_FILE = 'cpf'
    DELETE_FILE = 'rmf'
    RENAME_DIR = 'mvdir'


@dataclass(frozen=True, kw_only=True)
class DpFileOp:
    """A sync step: ``action`` plus source / destination (parent, path) and ``local_dir``.

    Only a copy and a folder rename have a destination, on the device; the source
    of every action but a copy is the device path itself.
    """

    action: str
    local_dir: str
    source_parent: str
    source_path: str
    destination_parent: str | None = None
    destination_path: str | None = None

    @property
    def device_parent(self) -> str:
        """The device-side folder the op acts in: the destination of a copy, else the source (B14)."""
        return self.source_parent if self.destination_parent is None else self.destination_parent

    @property
    def device_path(self) -> str:
        """The path below ``device_parent`` the op acts on."""
        return self.source_path if self.destination_path is None else self.destination_path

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
