"""The question a request to close the window asks when changes are not saved (B40)."""

from dpconfig.service_layer.ui_ports import Buttons


__all__ = ['UNSAVED_BUTTONS', 'UNSAVED_TEXT', 'UNSAVED_TITLE']

UNSAVED_TITLE = 'Unsaved changes'
UNSAVED_TEXT = 'Some changes are not saved.\n\nClose without saving?'
UNSAVED_BUTTONS = Buttons(yes='Close without saving', no='Cancel', danger=True)
