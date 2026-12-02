"""Process-wide setup the app runs at import of ``tk_gui`` (step L1b, from ``shared``), and its forced end.

``configure_process`` points OpenSSL at certifi's CA bundle (``SSL_CERT_FILE``)
and prints the DSVM reminder line, which ``shared`` did at its first import.
``end_process`` is the Yes to closing the window while a worker job runs (step 8.3).
"""

import os
import sys

import certifi

from dpconfig.adapters.console_log import console


__all__ = ['DSVM_REMINDER', 'configure_process', 'end_process']

DSVM_REMINDER = "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace."


def configure_process() -> None:
    """Set ``SSL_CERT_FILE`` to certifi's bundle and print the DSVM reminder."""
    os.environ['SSL_CERT_FILE'] = certifi.where()
    console.info('%s', DSVM_REMINDER)


def end_process() -> None:
    """End the process now, also when stdout is broken: a normal exit would wait for the running job's thread."""
    try:
        console.info('closed by the user while a job was running')
        if sys.stdout is not None:  # None under pythonw or --noconsole
            sys.stdout.flush()
    finally:
        os._exit(1)
