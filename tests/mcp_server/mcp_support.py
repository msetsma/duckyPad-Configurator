"""Temp-dir workspaces and tree helpers for the MCP server tests."""

from collections.abc import Mapping
from pathlib import Path

from dpconfig.entrypoints.mcp_server.tree_tools import Workspace


__all__ = ['make_workspace', 'snapshot', 'write_files']


def make_workspace(tmp_path: Path, label: str | None = None) -> Workspace:
    """A root under ``tmp_path``, an app-data folder beside it, an empty stdlib cache (the built-in stdlib)."""
    root = tmp_path / 'root'
    root.mkdir()
    return Workspace(
        root=root,
        app_data=str(tmp_path / 'appdata'),
        stdlib_dir=str(tmp_path / 'no_stdlib_cache'),
        label_of=lambda path: label,
    )


def write_files(base: Path, files: Mapping[str, str | bytes]) -> None:
    """Write ``{relative path: text or bytes}`` under ``base``; text as UTF-8 bytes, newlines as given."""
    for relative, content in files.items():
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode('utf-8') if isinstance(content, str) else content)


def snapshot(base: Path) -> dict[str, bytes | None]:
    """Every file (bytes) and folder (None) under ``base``, by POSIX path."""
    return {
        path.relative_to(base).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(base.rglob('*'))
    }
