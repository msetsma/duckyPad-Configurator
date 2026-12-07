import type { ProfileView } from '../generated/core-protocol';
import type { ProfileSettingCommand } from '../ProfileSettings';

/** Values shared across profiles by the Python editor. */
export class FakeProfileSettings {
  /** The last picked colour, shared with the key settings (checklist K9). */
  lastColor = '#ee82ee';
  private halfstepShown = false;

  async edit(profile: ProfileView, command: ProfileSettingCommand, askNotice: () => Promise<unknown>): Promise<ProfileView> {
    switch (command.name) {
      case 'set_profile_color': {
        this.lastColor = command.color;
        const component = (offset: number) => parseInt(command.color.slice(offset, offset + 2), 16);
        const luma = component(1) * 0.299 + component(3) * 0.587 + component(5) * 0.114;
        return { ...profile, bg_color: command.color, keys: profile.keys.map((key) => key.color ? key : {
          ...key, background: command.color, foreground: luma > 145 ? 'black' : 'white',
        }) };
      }
      case 'set_keydown_color':
        return profile.kd_color === null ? profile : { ...profile, kd_color: command.color };
      case 'set_keydown_color_enabled':
        return { ...profile, kd_color: command.enabled ? this.lastColor : null };
      case 'set_dim_unused':
        return { ...profile, dim_unused: command.value };
      case 'set_halfstep':
        if (!this.halfstepShown) {
          this.halfstepShown = true;
          await askNotice();
        }
        return { ...profile, upper_halfstep: command.upper, lower_halfstep: command.lower };
    }
  }
}
