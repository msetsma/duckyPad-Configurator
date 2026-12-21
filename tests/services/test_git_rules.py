from dpconfig.domain import git_rules as rules
from dpconfig.domain.git_rules import StringHit


def test_password_warning_only_identifies_commands_and_locations() -> None:
    key = 'profile_Work/KEY1-release.TXT'
    hits = rules.scan_script_strings(
        {
            key: (
                'REM substring note\nVAR $MY_STRING = 1\nDEFINE NUM 42\nDEFINE HEX 0x1F\n'
                'REM STRING private\n// STRING private\nSTRING  \n  STRING private\nstringln private\n'
                'STRING_DELAY 20 private\nSTRINGLN_DELAY 20 private\n'
                'STRING_BLOCK\nprivate\nEND_STRING\nSTRINGLN_BLOCK\nprivate\nEND_STRINGLN\n'
                'DEFINE TYPE STRING\nDEFINE LOGIN STRING private\nDEFINE SECRET private\n'
            ),
            'user_header.txt': 'DEFINE HEADER_SECRET private\nDEFINE OK 10\n',
            'notes.txt': 'STRING private',
        }
    )
    assert hits == (
        StringHit(key, 5, 'STRING'),
        StringHit(key, 6, 'STRING'),
        StringHit(key, 7, 'STRING'),
        StringHit(key, 8, 'STRING'),
        StringHit(key, 9, 'STRINGLN'),
        StringHit(key, 10, 'STRING_DELAY'),
        StringHit(key, 11, 'STRINGLN_DELAY'),
        StringHit(key, 12, 'STRING_BLOCK'),
        StringHit(key, 15, 'STRINGLN_BLOCK'),
        StringHit(key, 18, 'STRING'),
        StringHit(key, 19, 'STRING'),
        StringHit(key, 20, 'DEFINE'),
        StringHit('user_header.txt', 1, 'DEFINE'),
    )
    warning = rules.format_password_warning(hits)
    assert 'private' not in warning
    assert 'passwords' in warning and f'{key}:15' in warning and 'And 1 more.' in warning
    full_warning = rules.format_password_warning(hits, limit=20)
    assert 'user_header.txt:1' in full_warning and 'private' not in full_warning
    assert rules.scan_script_strings(
        {
            'profile_Work/key1.txt': 'DEFINE DONE END_REM\nREM_BLOCK\nDONE\nSTRING synthetic_pw\n',
            'profile_Work/key2.txt': 'STRING_BLOCK\nsecret\nEND_STRING // end\nDELAY 10\n',
        }
    ) == (
        StringHit('profile_Work/key1.txt', 1, 'DEFINE'),
        StringHit('profile_Work/key1.txt', 4, 'STRING'),
        StringHit('profile_Work/key2.txt', 1, 'STRING_BLOCK'),
    )
    assert rules.scan_script_blobs({'profile_Work/key1.txt': b'STRING secret\n\xff\xfe'}) == rules.ScriptScan(
        (StringHit('profile_Work/key1.txt', 1, 'STRING'),), ('profile_Work/key1.txt',)
    )
    bad_warning = rules.format_password_warning((), unreadable=('profile_Work/key1.txt',))
    assert 'unreadable UTF-8' in bad_warning and 'profile_Work/key1.txt' in bad_warning


def test_ignores_are_additive_and_stable() -> None:
    assert rules.merge_gitignore(None) == '*.dsb\nstate_dpp.sps\n'
    merged = rules.merge_gitignore('# custom\r\n*.dsb\r\nother')
    assert merged == '# custom\n*.dsb\nother\nstate_dpp.sps\n'
    assert rules.merge_gitignore(merged) == merged
    assert rules.stageable_paths(['a\\z', 'b', 'a/z', 'a/test.DSB', 'STATE_DPP.sPs', 'b/key.dsb.txt']) == (
        'a/z',
        'b',
        'b/key.dsb.txt',
    )


def test_status_handles_spaces_and_rename_sources_and_conflicts() -> None:
    status = rules.parse_porcelain_v2(
        '# branch.head dev\n# branch.upstream origin/dev\n# branch.ab +2 -3\n'
        '1 .M N... 100644 100644 100644 aaa aaa path with spaces\n'
        '1 .M N... 100644 100644 100644 aaa aaa tracked.dsb\n'
        '2 R. N... 100644 100644 100644 aaa aaa R100 new file\told file\n'
        'u UU N... 100644 100644 100644 100644 a b c conflict here\n'
        '? profile A/key1.txt\n? a.dsb\n? state_dpp.sps\n'
    )
    assert status == rules.ParsedPorcelain(
        'dev',
        False,
        False,
        'origin/dev',
        2,
        3,
        ('conflict here', 'new file', 'path with spaces', 'profile A/key1.txt', 'tracked.dsb'),
        True,
    )
    assert rules.parse_porcelain_v2('# branch.oid (initial)\0# branch.head main\0').unborn
    assert rules.parse_porcelain_v2('# branch.head (detached)\n').detached
    partial = rules.parse_porcelain_v2(
        '# branch.head main\n'
        '1 MM N... 100644 100644 100644 a b notes.txt\n'
        '1 D. N... 100644 000000 000000 a 000000 kept.txt\n'
        '1 D. N... 100644 000000 000000 a 000000 build.dsb\n'
        '? kept.txt\n? build.dsb\n'
    )
    assert partial.partially_staged == ('kept.txt', 'notes.txt')


def test_incoming_changes_are_scoped_to_the_open_profile_folder() -> None:
    changes = rules.parse_name_status(
        'R100\tpads/A/profile_Old Name/config.txt\tpads/A/profile_New/config.txt\n'
        'D\tpads/B/profile_Keep/config.txt\nM\tpads/A/profile_X/key1.txt\nA\tpads/A/header.txt\n'
    )
    assert changes[:2] == (('D', 'pads/A/profile_Old Name/config.txt'), ('A', 'pads/A/profile_New/config.txt'))
    assert rules.incoming_profile_deletes(changes, ['profile_Old Name', 'profile_Keep'], 'pads/A/') == ('Old Name',)
    assert rules.incoming_profile_deletes([('D', 'profile_work/config.txt')], ['profile_Work.'], '') == ('Work.',)
    assert rules.incoming_profile_deletes([('D', 'profile2_Example2/config.txt')], ['profile2_Example2'], '') == (
        'Example2',
    )
    assert rules.incoming_profile_deletes([('D', 'profile٢_Desk/config.txt')], ['profile٢_Desk'], '') == ('Desk',)
    assert rules.incoming_profile_deletes([('D', 'library/profile_Desk/config.txt')], ['profile_Desk'], 'Library/') == (
        'Desk',
    )
    assert rules.incoming_protected_hits([('M', 'library/profile_X/key1.txt')], {'profile_X'}, 'Library/') == (
        'profile_X/key1.txt',
    )
    assert rules.incoming_protected_hits([('M', 'profile_Desk/key3.txt')], {'profile_DESK/key3.txt'}, '') == (
        'profile_Desk/key3.txt',
    )
    assert rules.incoming_profile_deletes(
        [('D', 'profile_Empty/.keep')], ['profile_Empty', 'profile_Keep'], '', ['profile_Keep']
    ) == ('Empty',)
    assert (
        rules.incoming_profile_deletes(
            [('D', 'profile_work/config.txt'), ('A', 'profile_Work/config.txt')], ['profile_work'], ''
        )
        == ()
    )
    assert rules.incoming_protected_hits(changes, {'profile_X', 'header.txt'}, 'pads/A/') == (
        'header.txt',
        'profile_X/key1.txt',
    )
    assert rules.parse_name_status('R100\0old\0new\0M\0tab\tname\0') == (('D', 'old'), ('A', 'new'), ('M', 'tab\tname'))
