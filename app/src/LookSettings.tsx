// F24: the look in Settings: the theme, one swatch each (its dark editor and its accent), and Auto, Light or Dark.
import { Radio, RadioGroup } from '@ui-sdk/react/radio';
import { SegmentedControl, SegmentedControlIndicator, SegmentedControlItem } from '@ui-sdk/react/segmented-control';
import type { CSSProperties } from 'react';
import { THEME_CHOICES, THEMES, type Look, type ThemeChoice, type ThemeId } from './theme';
import { swatch } from './themes/build';

/** The theme list: a radio per theme with its swatch. */
export function ThemePicker({ look }: { look: Look }) {
  return (
    <RadioGroup className="theme-picker" aria-label="Theme" value={look.theme}
      onValueChange={(next) => { if (next) look.setTheme(next as ThemeId); }}>
      {THEMES.map(([id, label]) => {
        const colours = swatch(id);
        return (
          <Radio key={id} value={id} className="theme-swatch" aria-label={label}
            style={{ '--swatch-bg': colours.bg, '--swatch-accent': colours.accent } as CSSProperties}>
            <span className="theme-chip" aria-hidden="true"><span /></span>
            <span className="theme-name">{label}</span>
          </Radio>
        );
      })}
    </RadioGroup>
  );
}

/** Auto, Light or Dark; a theme with no light version shows its dark one whatever this says. */
export function SchemePicker({ look }: { look: Look }) {
  return (
    <SegmentedControl className="seg" aria-label="Light or dark" value={look.choice}
      onValueChange={(next) => { if (next) look.setChoice(next as ThemeChoice); }}>
      <SegmentedControlIndicator className="seg-indicator" />
      {THEME_CHOICES.map(([value, label]) => (
        <SegmentedControlItem key={value} value={value} className="seg-item">
          {label}
        </SegmentedControlItem>
      ))}
    </SegmentedControl>
  );
}
