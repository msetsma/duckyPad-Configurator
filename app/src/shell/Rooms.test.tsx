import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
// The Device and Settings rooms (F24 B3) and the command palette, which took the More menu's entries.
import { App } from '../App';
import { FakeCore, type FakeOptions } from '../transport/fake';

type User = ReturnType<typeof userEvent.setup>;

async function start(options: FakeOptions = {}) {
  const core = new FakeCore(options);
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  return { core, user };
}

const rail = () => within(screen.getByRole('navigation', { name: 'Rooms' }));

/** Goes to a room of the rail. */
async function room(user: User, name: 'Edit profiles' | 'Device' | 'Settings') {
  await user.click(rail().getByRole('button', { name: new RegExp(`^${name}`) }));
  if (name !== 'Edit profiles') await screen.findByRole('heading', { level: 1, name });
}

/** Clicks the button `label` of a room once it is on. */
async function pick(user: User, where: 'Device' | 'Settings', label: string | RegExp) {
  await room(user, where);
  const button = within(screen.getByRole('main')).getByRole('button', { name: label });
  await vi.waitFor(() => expect(button).toBeEnabled());
  await user.click(button);
}

/** Runs `label` from the command palette (Ctrl+K). */
async function palette(user: User, label: string) {
  await user.keyboard('{Control>}k{/Control}');
  const dialog = within(await screen.findByRole('dialog', { name: 'Command palette' }));
  await user.keyboard(label);
  await user.click(dialog.getByRole('option', { name: (name) => name.startsWith(label) }));
}

async function openFolder(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Open folder' }));
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
}

async function answer(user: ReturnType<typeof userEvent.setup>, text: RegExp, button: string) {
  await screen.findByText(text);
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: button }));
}

describe('links and folders', () => {
  it('opens each resource link through the core, also before a load', async () => {
    const { core, user } = await start();
    for (const label of ['User Manual', 'Profile Autoswitcher', 'Discord Chatroom', 'Troubleshooting', 'Accessories & Upgrades', 'Check out duckyPad Pro'])
      await pick(user, 'Settings', label);
    await palette(user, 'Standard library docs');
    await vi.waitFor(() => expect(core.opened).toEqual([
      'link:user_manual', 'link:autoswitcher', 'link:discord', 'link:troubleshooting', 'link:store', 'link:duckypad_pro', 'link:stdlib_docs',
    ]));
  });

  it('shows the backups notice, then the core opens the folder', async () => {
    const { core, user } = await start();
    await pick(user, 'Device', 'Open backups folder');
    await answer(user, /All your backups are here!/, 'OK');
    await vi.waitFor(() => expect(core.opened).toEqual(['folder:backups']));
  });

  it('opens the log folder through the core without a question, also before a load', async () => {
    const { core, user } = await start();
    await pick(user, 'Settings', 'Open logs folder');
    await vi.waitFor(() => expect(core.opened).toEqual(['folder:logs']));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });
});

describe('the standard library fetch', () => {
  it('offers to show the fetched file once the fetch this page started ends', async () => {
    const { core, user } = await start();
    await palette(user, 'Fetch latest standard library');
    await answer(user, /Fetch result: SUCCESS/, 'Yes');
    await vi.waitFor(() => expect(core.opened).toEqual(['folder:stdlib']));
    expect(core.sent.filter((m) => m.type === 'cmd' && m.command.name === 'fetch_stdlib')).toHaveLength(1);
  });

  it('shows nothing for a fetch the page did not start', async () => {
    const { core } = await start();
    act(() => core.publish({ stdlib_fetch: { running: false, result: 'NETWORK_ERROR' } }));
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByText(/Fetch result/)).toBeNull();
  });
});

describe('the app update notice', () => {
  const AVAILABLE = { text: 'This app (5.0.0): Update available! Click me!', update_available: true, tag: 'v5.0.1' };

  it('marks the Settings room and installs the release the core found once the user confirms', async () => {
    const { core, user } = await start();
    act(() => core.publish({ app_update: AVAILABLE }));
    await rail().findByRole('button', { name: 'Settings (update available)' });
    await pick(user, 'Settings', /Update available/);
    await screen.findByText(/duckyPad Configurator v5\.0\.1 is available/);
    expect(core.installed).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Install and restart' }));
    await vi.waitFor(() => expect(core.installed).toEqual(['v5.0.1']));
    await vi.waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(core.opened).toEqual([]);
  });

  it('installs nothing when the user declines', async () => {
    const { core, user } = await start();
    act(() => core.publish({ app_update: AVAILABLE }));
    await pick(user, 'Settings', /Update available/);
    await answer(user, /is available/, 'Not now');
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(core.installed).toEqual([]);
  });

  it('keeps Install off while an operation runs, so no install closes the app during a Save', async () => {
    const { core, user } = await start();
    act(() => core.publish({ app_update: AVAILABLE }));
    await pick(user, 'Settings', /Update available/);
    const install = await screen.findByRole('button', { name: 'Install and restart' });
    act(() => core.startOperation('save'));
    await vi.waitFor(() => expect(install).toBeDisabled());
    act(() => core.endOperation());
    await vi.waitFor(() => expect(install).toBeEnabled());
  });

  it('shows why a download failed and still offers the release page', async () => {
    const { core, user } = await start();
    core.updateError = 'the release has no latest.json';
    act(() => core.publish({ app_update: AVAILABLE }));
    await pick(user, 'Settings', /Update available/);
    await user.click(await screen.findByRole('button', { name: 'Install and restart' }));
    await answer(user, /could not be installed: the release has no latest\.json/, 'Release page');
    await vi.waitFor(() => expect(core.opened).toEqual(['link:releases']));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('opens the release list when the core names no release', async () => {
    const { core, user } = await start();
    act(() => core.publish({ app_update: { ...AVAILABLE, tag: null } }));
    await pick(user, 'Settings', /Update available/);
    await vi.waitFor(() => expect(core.opened).toEqual(['link:releases']));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('shows the check result as a disabled button otherwise', async () => {
    const { core, user } = await start();
    act(() => core.publish({ app_update: { text: 'This app (5.0.0): Up to date', update_available: false, tag: null } }));
    await room(user, 'Settings');
    expect(within(screen.getByRole('main')).getByRole('button', { name: /Up to date/ })).toBeDisabled();
    expect(rail().getByRole('button', { name: 'Settings' })).toBeInTheDocument();
  });
});

describe('import and export', () => {
  it('keeps Import and Export off until a load', async () => {
    const { user } = await start();
    await room(user, 'Device');
    expect(screen.getByRole('button', { name: 'Import profile...' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Export profiles...' })).toBeDisabled();
  });

  it('imports a profile at the end of the list and selects it', async () => {
    const { user } = await start();
    await openFolder(user);
    await pick(user, 'Device', 'Import profile...');
    await answer(user, /Select a duckyPad_Profile.zip file/, 'OK');
    await room(user, 'Edit profiles');
    await screen.findByRole('heading', { name: 'Imported' });
    const names = within(screen.getByRole('tablist', { name: 'Profiles' })).getAllByRole('tab').map((tab) => tab.querySelector('.name')!.textContent);
    expect(names).toEqual(['Shortcuts', 'Media', 'Imported']);
    expect(screen.getByRole('tab', { name: 'Imported' })).toHaveAttribute('aria-selected', 'true');
  });

  it('exports the picked profiles into the chosen folder', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await pick(user, 'Device', 'Export profiles...');
    const picker = await screen.findByRole('dialog', { name: 'Select-a-Profile' });
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    expect(screen.getByRole('dialog', { name: 'Select-a-Profile' })).toBeInTheDocument(); // nothing picked: nothing happens
    await user.click(within(picker).getByRole('checkbox', { name: 'Media' }));
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    await answer(user, /Export Complete!/, 'No');
    await vi.waitFor(() => expect(core.exported).toEqual(['/example/profiles/duckyPad_Profile_Media.zip']));
    expect(screen.queryByRole('dialog', { name: 'Select-a-Profile' })).toBeNull();
    expect(core.sent).toContainEqual(expect.objectContaining({
      command: { name: 'export_profiles', profiles: [1], folder: '/example/profiles' },
    }));
  });

  it('keeps the picker open when the folder dialog is cancelled', async () => {
    const { core, user } = await start({ pickerPath: null });
    act(() => core.publish({ editable: true, connection: 'local_dir', device_model: 'pro', profile_names: ['a', 'b'] }));
    await pick(user, 'Device', 'Export profiles...');
    const picker = await screen.findByRole('dialog', { name: 'Select-a-Profile' });
    await user.click(within(picker).getByRole('button', { name: 'Select all' }));
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    await vi.waitFor(() => expect(within(picker).getByRole('button', { name: 'Select' })).toBeEnabled());
    expect(screen.getByRole('dialog', { name: 'Select-a-Profile' })).toBeInTheDocument();
    expect(core.sent.some((m) => m.type === 'cmd' && m.command.name === 'export_profiles')).toBe(false);
  });
});

describe('edit room', () => {
  it('keeps open editor groups and cached scripts when returning from another room, and hides the navigator', async () => {
    const { user } = await start();
    await openFolder(user);
    await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
    const pressScript = await screen.findByRole('textbox', { name: 'On Press script' });
    const expectedText = pressScript.textContent;
    expect(expectedText).toBeTruthy();

    document.body.focus();
    await user.keyboard('{Control>}\\{/Control}');
    await vi.waitFor(() => expect(screen.getAllByRole('region', { name: /^Editor group \d$/ })).toHaveLength(2));
    await user.click(screen.getByRole('button', { name: 'Key 2, empty' }));
    await vi.waitFor(() => expect(screen.getByRole('textbox', { name: 'On Press script of Copy, not focused' })).toHaveTextContent(expectedText!));

    await room(user, 'Device');
    expect(screen.queryByRole('complementary', { name: 'Navigator' })).toBeNull();
    await room(user, 'Edit profiles');
    expect(screen.getByRole('complementary', { name: 'Navigator' })).toBeVisible();
    expect(screen.getAllByRole('region', { name: /^Editor group \d$/ })).toHaveLength(2);
    expect(screen.getByRole('textbox', { name: 'On Press script of Copy, not focused' })).toHaveTextContent(expectedText!);

    await palette(user, 'Show or hide the navigator');
    expect(screen.queryByRole('complementary', { name: 'Navigator' })).toBeNull();
    expect(screen.getAllByRole('region', { name: /^Editor group \d$/ })).toHaveLength(2);
    await palette(user, 'Show or hide the navigator');
    expect(screen.getByRole('complementary', { name: 'Navigator' })).toBeVisible();
  });
});
