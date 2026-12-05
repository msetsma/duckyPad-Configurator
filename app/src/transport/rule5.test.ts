import { expect, it } from 'vitest';

// README rule 5: the UI reaches the shell through one module. Only transport/tauri.ts may import Tauri.
it('imports @tauri-apps only in transport/tauri.ts', () => {
  const sources = import.meta.glob('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
  const importers = Object.entries(sources)
    .filter(([path, text]) => !/\.test\.tsx?$/.test(path) && /from\s+['"]@tauri-apps\//.test(text))
    .map(([path]) => path);
  expect(Object.keys(sources)).toContain('../App.tsx'); // the glob reaches the whole of src/
  expect(importers).toEqual(['./tauri.ts']);
});
