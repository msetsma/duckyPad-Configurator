import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { installPageLog } from './pageLog';
import { applyStoredTheme } from './theme';
import { pickTransport } from './transport';
import './styles/index.css';

applyStoredTheme();

const transport = pickTransport();
installPageLog(window, transport);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App transport={transport} />
  </StrictMode>,
);
