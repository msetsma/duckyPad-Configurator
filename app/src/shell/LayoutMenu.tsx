// Owner round 2, item 54: VS Code's Customize Layout, on the rail: show or hide the navigator and the Problems panel,
// and put the pane sizes back. Each entry is also a command in the palette (`commands.ts`, section "view").
import {
  Menu, MenuCheckboxItem, MenuContent, MenuItem, MenuItemIndicator, MenuSeparator, MenuTrigger,
} from '@ui-sdk/react/menu';
import { Icon } from '../icons';
import type { Panes } from './panes';

export function LayoutMenu({ panes, onEdit }: { panes: Panes; onEdit: () => void }) {
  const { sizes } = panes;
  const check = <MenuItemIndicator keepMounted className="menu-check"><Icon name="tick" /></MenuItemIndicator>;
  return (
    <Menu>
      <MenuTrigger className="rail-btn" aria-label="Customize layout" title="Customize layout: navigator, Problems, pane sizes">
        <Icon name="layout" />
      </MenuTrigger>
      <MenuContent className="profile-menu layout-menu" side="right" align="end">
        <MenuCheckboxItem value="navigator" checked={!sizes.navHidden} onCheckedChange={(shown) => { onEdit(); panes.toggleNav(shown); }}>
          {check}Navigator<kbd aria-hidden="true">profiles and pad</kbd></MenuCheckboxItem>
        <MenuCheckboxItem value="problems" checked={sizes.problemsOpen} onCheckedChange={(open) => { onEdit(); panes.toggleProblems(open); }}>
          {check}Problems panel<kbd aria-hidden="true">Ctrl+Shift+M</kbd></MenuCheckboxItem>
        <MenuSeparator className="menu-separator" />
        <MenuItem disabled={!panes.changed} onSelect={() => panes.reset()}>Reset pane sizes</MenuItem>
      </MenuContent>
    </Menu>
  );
}
