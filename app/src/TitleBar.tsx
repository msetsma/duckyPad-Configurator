import type { ReactNode } from 'react';

/** The bar over the workspace: the app's name and the app-wide commands (`children`). */
export function TitleBar({ children }: { children: ReactNode }) {
  return (
    <header className="titlebar">
      <div className="brand">
        duckyPad Configurator<small>v{__APP_VERSION__}</small>
      </div>
      <div className="titlebar-actions">{children}</div>
    </header>
  );
}
