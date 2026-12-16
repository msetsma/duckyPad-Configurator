// F24 B3: a room's button for a page command (`commands.ts`), so the room and the command palette run the same handler
// and are off at the same time.
import type { PageCommand } from '../commands';
import { Button, type ButtonTier } from '../Button';
import type { IconName } from '../icons';

export function CommandButton({ commands, id, tier, icon, label }: {
  commands: readonly PageCommand[];
  id: string;
  tier?: ButtonTier;
  icon?: IconName;
  /** The button's text when it differs from the command's label. */
  label?: string;
}) {
  const command = commands.find((item) => item.id === id);
  if (!command) return null;
  return (
    <Button tier={tier} icon={icon} disabled={command.disabled} onClick={command.run}
      title={command.keys ? `${command.label} (${command.keys})` : undefined}>
      {label ?? command.label}
    </Button>
  );
}
