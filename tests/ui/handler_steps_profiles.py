"""Handler-runner steps for the Profiles frame: the list edits, the colours and the option boxes.

Moved out of ``handler_runner.py`` in step 7.9e (it had reached the 800-line
limit); ``handler_runner.STEPS`` runs them in the same order as before.
"""

from handler_support import Context, Observed, app_of, profile_names, select_profile, selected_profile, state_of


__all__ = ['step_profile_list_edits', 'step_profile_settings', 'step_profile_toggles']


def step_profile_list_edits(ctx: Context) -> Observed:
    g = ctx.g
    select_profile(g, 0)
    seen: Observed = {}
    ctx.dialogs.answer('askstring', 'New', 'Dup', 'Ren', 'MEDIA', 'gaming.', 'cODING', 'Coding')
    ctx.dialogs.answer('askyesno', True, False, True)
    for label, button in (
        ('add', 'add'),
        ('dupe', 'duplicate'),
        ('rename', 'rename'),
        ('up', 'up'),
        ('down', 'down'),
        ('remove', 'remove'),
    ):
        getattr(app_of(g).profiles.buttons, button).invoke()
        seen[label] = profile_names(g)
        seen[label + '_selected'] = selected_profile(g)
    select_profile(g, 1)
    app_of(g).profiles.buttons.remove.invoke()
    seen['remove_declined'] = profile_names(g)
    app_of(g).profiles.buttons.remove.invoke()
    seen['remove_new'] = profile_names(g)
    select_profile(g, 0)
    for label in ('case_clash', 'dot_clash', 'own_case', 'restored'):
        app_of(g).profiles.buttons.rename.invoke()
        seen['rename_' + label] = profile_names(g)
    return seen


def step_profile_settings(ctx: Context) -> Observed:
    g = ctx.g
    select_profile(g, 0)
    ctx.dialogs.answer('askcolor', ((1, 2, 3), '#010203'), ((4, 5, 6), '#040506'))
    g['PROFILES_CALLBACKS'].bg_color(None)
    profile = state_of(g).session.profiles[0]
    seen: Observed = {'bg_color': profile.bg_color, 'kd_color_before': profile.kd_color}
    seen['last_rgb_after_bg'] = list(state_of(g).last_rgb)
    app_of(g).profiles.options.keydown_color.box.invoke()
    seen['kd_color_unchecked'] = profile.kd_color
    app_of(g).profiles.options.keydown_color.box.invoke()
    seen['kd_color_rechecked'] = profile.kd_color
    g['PROFILES_CALLBACKS'].kd_color(None)
    seen['kd_color_picked'] = profile.kd_color
    seen['last_rgb_after_kd'] = list(state_of(g).last_rgb)
    return seen


def step_profile_toggles(ctx: Context) -> Observed:
    """Dim, the two half-step boxes and Rotate, each read back before and after its click."""
    g = ctx.g
    profile = state_of(g).session.profiles[selected_profile(g)]
    seen: Observed = {'halfstep_notice_before': state_of(g).notices.halfstep_shown}
    options = app_of(g).profiles.options
    for label, checkbox, attribute in (
        ('dim_unused', options.dim_unused.box, 'dim_unused'),
        ('upper_halfstep', options.upper_halfstep.box, 'is_upper_re_halfstep'),
        ('lower_halfstep', options.lower_halfstep.box, 'is_lower_re_halfstep'),
        ('landscape', app_of(g).key_grid.onboard.rotate.box, 'is_landscape'),
    ):
        before = getattr(profile, attribute)
        checkbox.invoke()
        seen[label] = [before, getattr(profile, attribute)]
    seen['halfstep_notice_after'] = state_of(g).notices.halfstep_shown
    return seen
