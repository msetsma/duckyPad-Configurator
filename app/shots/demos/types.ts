import type { Page } from '@playwright/test';

/** One short usage GIF: where it runs and what it does. Keep a demo under about 12 s. */
export interface Demo {
  /** `app` runs against the built page and the fake core; otherwise a file in docs/ui-redesign/mockups/. */
  target: 'app' | { mockup: string };
  run(page: Page): Promise<void>;
}
