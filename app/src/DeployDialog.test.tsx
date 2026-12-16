// Owner issue 17: the Deploy modal's stages, end and no-write end.
import { describe, expect, it } from 'vitest';
import type { CoreView } from './core/client';
import { deployOutcome } from './DeployDialog';

const view = (operation: string | null, finished: CoreView['finished'] = null) =>
  ({ state: { operation }, finished }) as unknown as CoreView;
const ended = (status: string | null) => ({ operation: 'deploy', status, unsaved: false, result: null });

describe('deployOutcome', () => {
  it('runs while Deploy runs, then says how it ended', () => {
    expect(deployOutcome(view('deploy'), false)).toBe('running');
    expect(deployOutcome(view(null, ended('Done!')), true)).toBe('done');
    expect(deployOutcome(view(null, ended('Saved, but not ejected')), true)).toBe('done');
    expect(deployOutcome(view(null, ended('Save FAILED!')), true)).toBe('failed');
  });

  it('shows nothing after a Deploy that wrote nothing (cancelled at its preview, no pad), or after another operation', () => {
    expect(deployOutcome(view(null, ended('Save cancelled')), false)).toBeNull();
    expect(deployOutcome(view(null, { ...ended('Done!'), operation: 'save' }), true)).toBeNull();
    expect(deployOutcome(view('save'), true)).toBeNull();
  });
});
