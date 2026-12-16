"""Names the dead-code check (vulture) must treat as used, each with the reason.

F8 S1 adds the pad copy store before anything calls it (docs/plan-f8-offline-save-deploy.md):
step S3 calls these. Delete each line once S3 uses the name.
"""

from dpconfig.adapters.pad_copy_store import PadCopyStore


__all__ = ['F8_S3_CALLS']


F8_S3_CALLS = (
    PadCopyStore.find,
    PadCopyStore.unlinked,
    PadCopyStore.create,
    PadCopyStore.read_last_open,
    PadCopyStore.write_last_open,
)
