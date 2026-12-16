// The fake core's Import and Export (slice 4.7): the dialogs of `save_flow.import_profile` and
// `export_flow.save_and_zip` in their order, over the fake's profile list. No file is read or written.
import type { ProfileView, Question } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>) => Promise<unknown>;

/** The profile every fake import adds (the zip's content is not read). */
export const IMPORTED_PROFILE: ProfileView = {
  name: 'Imported', bg_color: '#2d7d46', kd_color: null, dim_unused: true, landscape: false,
  upper_halfstep: false, lower_halfstep: false, keys: [],
};

/** Import's questions as the core asks them; the profile to add at the end, or null. */
export async function fakeImport(ask: Ask, names: readonly string[], max: number): Promise<ProfileView | null> {
  if (names.length >= max) {
    await ask({ kind: 'showerror', title: 'Error', message: `A duckyPad holds at most ${max} profiles.\n\nRemove one, then import again.` });
    return null;
  }
  await ask({ kind: 'showinfo', title: 'Import', message: 'Select a duckyPad_Profile.zip file' });
  const file = await ask({ kind: 'askopenfilename', title: 'Select a file', message: null });
  if (typeof file !== 'string' || !file) return null;
  if (names.some((name) => name.toLowerCase() === IMPORTED_PROFILE.name.toLowerCase())) {
    await ask({ kind: 'showerror', title: 'Error', message: `A profile named "${IMPORTED_PROFILE.name}" already exists.\n\nRename or remove it, then import again.` });
    return null;
  }
  return IMPORTED_PROFILE;
}

/** Export's questions as the core asks them; the zips it would write, or null when it wrote none. */
export async function fakeExport(ask: Ask, names: readonly string[], rows: readonly number[], folder: string | null): Promise<string[] | null> {
  if (!rows.length) return null;
  const where = folder ?? await ask({ kind: 'askdirectory', title: 'Export Location', message: null });
  if (typeof where !== 'string' || !where) return null;
  const zips = rows.map((row) => `${where}/duckyPad_Profile_${names[row]}.zip`);
  await ask({ kind: 'askyesno', title: 'Info', message: 'Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?' });
  return zips;
}
