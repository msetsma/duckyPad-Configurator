import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Button, type ButtonTier } from './Button';
import type { Question } from './generated/core-protocol';
import { ConnectDiffLists, SavePreviewLists } from './SavePreviewLists';

type AnswerValue = boolean | number | string | null;

interface Choice {
  label: string;
  value: AnswerValue;
  tier: ButtonTier;
}

/**
 * The buttons of a core question in their order: the first one takes the focus, so a warning and OK/Cancel put No
 * or Cancel first. The labels come from the core (F18 R7); without them the kind's Yes and No, OK and Cancel, or OK.
 */
function choices({ kind, buttons, choices: labels }: Question): Choice[] {
  const yesTier: ButtonTier = buttons?.danger ? 'danger' : 'primary';
  const yes = (fallback: string): Choice => ({ label: buttons?.yes ?? fallback, value: true, tier: yesTier });
  const no = (fallback: string): Choice => ({ label: buttons?.no ?? fallback, value: false, tier: 'secondary' });
  switch (kind) {
    case 'askyesno':
      return [yes('Yes'), no('No')];
    case 'askyesno_warning':
      return [no('No'), yes('Yes')];
    case 'askokcancel':
      return [no('Cancel'), yes('OK')];
    case 'save_preview':
      return [no('Cancel'), yes('Save')];
    case 'connect_diff': // F8: Cancel first, then each answer by its index
      return [{ label: 'Cancel', value: -1, tier: 'secondary' },
        ...labels.map((label, index): Choice => ({ label, value: index, tier: index === 0 ? 'danger' : 'primary' }))];
    case 'askchoice': // Cancel first and focused, choices neutral so no choice is a scrambling default
      return [{ label: 'Cancel', value: -1, tier: 'secondary' },
        ...labels.map((label, index): Choice => ({ label, value: index, tier: 'secondary' }))];
    default:
      return [{ ...yes('OK'), value: null }];
  }
}

/** A core question (or message) as a modal; the answer goes back with `onAnswer`. */
export function QuestionDialog({ question, onAnswer }: { question: Question; onAnswer: (value: AnswerValue) => void }) {
  // Not dismissible: Escape has no safe answer, since No goes on writing for some questions (D17).
  // Errors stay usable so a failure during the question can still be read and dismissed.
  return (
    <AlertDialog open dismissible={false} persistentElements={['.errors']}>
      <AlertDialogBackdrop className="question-backdrop" />
      <AlertDialogContent className="question" data-kind={question.kind} data-danger={question.buttons?.danger || undefined}>
        <AlertDialogTitle>{question.title ?? 'Question'}</AlertDialogTitle>
        {question.message && <AlertDialogDescription>{question.message}</AlertDialogDescription>}
        {question.preview && <SavePreviewLists preview={question.preview} />}
        {question.diff && <ConnectDiffLists diff={question.diff} />}
        <div className="question-actions">
          {choices(question).map(({ label, value, tier }) => (
            <AlertDialogClose key={String(value)} render={<Button tier={tier} />} onClick={() => onAnswer(value)}>
              {label}
            </AlertDialogClose>
          ))}
        </div>
      </AlertDialogContent>
    </AlertDialog>
  );
}
