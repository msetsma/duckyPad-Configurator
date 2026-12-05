"""Entry file of the core process's frozen build (F2 phase 3): the core over stdio, without a window.

``python duckypad_core.py`` from ``src/`` does the same as ``python -m dpconfig.entrypoints.core_process``.
The protocol is in docs/f2-new-ui/core-protocol.md.
"""

from dpconfig.entrypoints.core_process.core import main


if __name__ == '__main__':
    main()
