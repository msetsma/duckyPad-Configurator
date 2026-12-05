"""``python -m dpconfig.entrypoints.core_process``: the core over stdio, without a window (F2 phase 3)."""

from dpconfig.entrypoints.core_process.core import main


__all__ = ['main']

if __name__ == '__main__':
    main()
