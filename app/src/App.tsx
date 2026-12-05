import { useEffect, useState, useSyncExternalStore } from 'react';
import { CoreClient, type UiError } from './core/client';
import { statusLine } from './status';
import { useTheme, type ThemeChoice } from './theme';
import type { Transport } from './transport';

/** Window title (feature A1). */
export const TITLE = `duckyPad Configurator v${__APP_VERSION__}`;

export function App({ transport }: { transport: Transport }) {
  const [client, setClient] = useState<CoreClient | null>(null);
  const [theme, setTheme] = useTheme(transport);

  useEffect(() => {
    const next = new CoreClient(transport);
    setClient(next);
    void next.start();
    return () => next.dispose();
  }, [transport]);

  useEffect(() => {
    transport.setWindowTitle(TITLE).catch(() => {});
  }, [transport]);

  return client ? <Frame client={client} theme={theme} onTheme={setTheme} /> : null;
}

interface FrameProps {
  client: CoreClient;
  theme: ThemeChoice;
  onTheme: (choice: ThemeChoice) => void;
}

/** Layout B: top bar, the pad on a canvas, and a bottom bar with the status and Connect and Save. */
function Frame({ client, theme, onTheme }: FrameProps) {
  const view = useSyncExternalStore(client.subscribe, client.getView);
  const state = view.phase === 'ready' ? view.state : null;
  const busy = !!state?.operation;
  const status = statusLine(view);

  return (
    <div className="app">
      <div className="work" inert={busy}>
        <header className="topbar">
          <div className="brand">
            duckyPad Configurator<small>v{__APP_VERSION__}</small>
          </div>
          <nav className="profiles" aria-label="Profiles" />
          <label className="theme-pick">
            Theme
            <select value={theme} onChange={(e) => onTheme(e.target.value as ThemeChoice)}>
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
        </header>
        <main className="stage">
          <section className="canvas">
            {state && state.connection !== 'none' ? (
              <p className="loaded">{state.profile_names.length} profiles loaded.</p>
            ) : (
              <div className="empty-card">
                <b>No duckyPad loaded</b>
                <p>Plug in your duckyPad and press Connect, or open a backup or profile folder to edit it offline.</p>
              </div>
            )}
          </section>
        </main>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </div>

      <footer className="bottombar">
        <div className="status-row" role="status" aria-live="polite" data-testid="status">
          <span className={`dot ${status.tone}`} />
          <div>
            <div className="status-title">{status.title}</div>
            {status.sub && <div className="sub">{status.sub}</div>}
          </div>
        </div>
        <div className="actions">
          {/* Connect and Save come with slices 4.8 and 4.9; until then they stay off. */}
          <button className="btn" disabled>
            Connect
          </button>
          <div className="save-wrap">
            <button className="btn primary" disabled>
              {busy && state?.operation === 'save' ? 'Saving...' : 'Save'}
            </button>
            {state?.unsaved && !busy && <span className="unsaved">Unsaved</span>}
          </div>
        </div>
      </footer>

      <ErrorList errors={view.errors} onDismiss={(id) => client.dismissError(id)} />
    </div>
  );
}

/** Core and shell errors (feature A17), kept until dismissed. They sit above the busy overlay. */
function ErrorList({ errors, onDismiss }: { errors: UiError[]; onDismiss: (id: number) => void }) {
  if (errors.length === 0) return null;
  return (
    <div className="errors" aria-label="Errors">
      {errors.map((e) => (
        <div className="error-card" role="alert" key={e.id}>
          <div className="error-head">
            <b>{e.title}</b>
            <button className="btn ghost" onClick={() => onDismiss(e.id)} aria-label={`Dismiss: ${e.title}`}>
              Dismiss
            </button>
          </div>
          {e.detail && <pre>{e.detail}</pre>}
        </div>
      ))}
    </div>
  );
}
