import type { SaveStep, SaveStepName } from './generated/core-protocol';
import { Icon } from './icons';

const LABELS: Record<SaveStepName, string> = {
  compile: 'Compile',
  backup: 'Backup',
  write: 'Write',
  eject: 'Eject',
  reboot: 'Reboot',
};

/** Save's steps in the status bar while it runs (F18 R9): the ones done, the one running, the ones to come. */
export function SaveSteps({ step }: { step: SaveStep }) {
  const at = step.steps.indexOf(step.step);
  return (
    <ol className="save-steps" aria-label="Save steps">
      {step.steps.map((name, i) => {
        const where = i < at ? 'done' : i === at ? 'current' : 'todo';
        return (
          <li key={name} className={where} aria-current={where === 'current' ? 'step' : undefined}>
            {where === 'done' && <Icon name="check" />}
            {LABELS[name]}
          </li>
        );
      })}
    </ol>
  );
}
