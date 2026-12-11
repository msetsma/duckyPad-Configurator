import type { ComponentProps } from 'react';
import { Icon, type IconName } from './icons';

/** Primary: the one main action of a view or dialog. Quiet: frequent small actions. Danger: actions that remove. */
export type ButtonTier = 'primary' | 'secondary' | 'quiet' | 'danger';

interface ButtonProps extends ComponentProps<'button'> {
  tier?: ButtonTier;
  icon?: IconName;
}

/**
 * The app's one button (F18 R2): a native button in a tier, with an optional icon before the label. A ui-sdk part
 * that is a button renders it through `render`, as in `<DialogClose render={<Button tier="primary" />}>`, so the
 * part keeps its behaviour and every button shares one look. With an icon and no label, name it with `aria-label`.
 */
export function Button({ tier = 'secondary', icon, type = 'button', className, children, ...props }: ButtonProps) {
  const classes = ['btn', tier, icon && children == null ? 'icon-only' : null, className].filter(Boolean).join(' ');
  return (
    <button type={type} className={classes} {...props}>
      {icon && <Icon name={icon} />}
      {children}
    </button>
  );
}
