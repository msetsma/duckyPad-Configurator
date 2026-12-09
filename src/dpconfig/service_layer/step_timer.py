"""How long each step of Save takes, one INFO line per step (F16), so a slow Save can be split into its steps.

The lines go to the logger ``dpconfig.save``. The core, ``push`` and the MCP server write
them to their log (``log_setup``); the Tk app configures no logging, so it drops them
and prints what it always printed (D16). A line holds the step's name and seconds only.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager


__all__ = ['Clock', 'timed']

Clock = Callable[[], float]

logger = logging.getLogger('dpconfig.save')


@contextmanager
def timed(clock: Clock, step: str) -> Iterator[None]:
    """Log ``step``'s duration by ``clock`` (seconds) when its block ends: ``done`` or, on an exception, ``stopped``."""
    start = clock()
    finished = False
    try:
        yield
        finished = True
    finally:
        outcome = 'done' if finished else 'stopped'
        logger.info('step %s %s in %.3f s', step, outcome, clock() - start)
