// Slice 4.9: Connect's device picker (C5, DV-4), the page's form of the core's `pick_device` question.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogDescription, DialogTitle } from '@ui-sdk/react/dialog';
import { Listbox, ListboxItem } from '@ui-sdk/react/listbox';
import { useState, type KeyboardEvent } from 'react';
import type { DeviceChoice, Question } from './generated/core-protocol';

/** Tk's heading of the picker (`ui_dialogs.pick_duckypad`). */
export const PICKER_HEADING = 'Multiple duckyPads detected!';

interface DevicePickerProps {
  question: Question;
  /** The row picked, or -1 for Cancel (Escape, the Cancel button). */
  onAnswer: (row: number) => void;
}

/**
 * Model, Serial and Firmware per duckyPad the scan found. Arrows move, Enter or a double-click picks, Select picks
 * the selected row (nothing when none is), Escape or Cancel stops Connect (-1), as closing Tk's picker does.
 */
export function DevicePicker({ question, onAnswer }: DevicePickerProps) {
  const [selected, setSelected] = useState<string | null>(null);
  // An older core sends only Tk's text rows: show each as one column.
  const rows: readonly DeviceChoice[] = question.devices.length
    ? question.devices : question.choices.map((row) => ({ model: row.trim(), serial: '', firmware: '' }));

  function onKeyDown(event: KeyboardEvent<HTMLElement>): void {
    if (event.key !== 'Enter') return;
    const option = (event.target as HTMLElement).closest('[role="option"]');
    const options = [...event.currentTarget.querySelectorAll('[role="option"]')];
    const row = option ? options.indexOf(option) : -1;
    if (row < 0) return;
    event.preventDefault();
    onAnswer(row);
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onAnswer(-1); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question device-picker" initialFocus="[role='listbox']">
        <DialogTitle>{question.title ?? 'Select a duckyPad'}</DialogTitle>
        <DialogDescription>{PICKER_HEADING} Pick the one to connect.</DialogDescription>
        <div className="device-columns" aria-hidden="true"><span>Model</span><span>Serial</span><span>Firmware</span></div>
        <Listbox className="device-rows" aria-label="duckyPads" value={selected} onKeyDown={onKeyDown}
          onValueChange={(value) => setSelected(typeof value === 'string' ? value : null)}>
          {rows.map((row, index) => (
            <ListboxItem key={index} value={String(index)} className="device-row" onDoubleClick={() => onAnswer(index)}
              aria-label={[row.model, row.serial && `serial ${row.serial}`, row.firmware && `firmware ${row.firmware}`].filter(Boolean).join(', ')}>
              <span>{row.model}</span><span>{row.serial}</span><span>{row.firmware}</span>
            </ListboxItem>
          ))}
        </Listbox>
        <div className="question-actions">
          <DialogClose type="button" className="btn">Cancel</DialogClose>
          <button type="button" className="btn primary" aria-disabled={selected === null}
            onClick={() => { if (selected !== null) onAnswer(Number(selected)); }}>Select</button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
