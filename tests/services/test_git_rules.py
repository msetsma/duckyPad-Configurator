from dpconfig.domain import git_rules as rules
from dpconfig.domain.git_rules import StringHit


def test_password_warning_only_identifies_commands_and_locations() -> None:
    key = 'profile_Work/KEY1-release.TXT'
    hits = rules.scan_script_blobs(
        {
            key: (
                b'REM substring note\nVAR $MY_STRING = 1\nDELAY 42\n'
                b'REM STRING private\n// STRING private\nSTRING  \n  STRING private\nstringln private\n'
                b'STRING_DELAY 20 private\nSTRINGLN_DELAY 20 private\n'
                b'STRING_BLOCK\nprivate\nEND_STRING\nSTRINGLN_BLOCK\nprivate\nEND_STRINGLN\n'
                b'DEFINE TYPE STRING\nDEFINE PIN 846291\nUSE_UH\n'
            ),
            'user_header.txt': b'DEFINE HEADER_SECRET private\nDEFINE PIN 1234\n',
            'notes.txt': b'STRING private',
        }
    ).hits
    assert hits == (
        StringHit(key, 4, 'STRING'),
        StringHit(key, 5, 'STRING'),
        StringHit(key, 6, 'STRING'),
        StringHit(key, 7, 'STRING'),
        StringHit(key, 8, 'STRINGLN'),
        StringHit(key, 9, 'STRING_DELAY'),
        StringHit(key, 10, 'STRINGLN_DELAY'),
        StringHit(key, 11, 'STRING_BLOCK'),
        StringHit(key, 14, 'STRINGLN_BLOCK'),
        StringHit(key, 17, 'DEFINE'),
        StringHit(key, 18, 'DEFINE'),
        StringHit(key, 19, 'USE_UH'),
        StringHit('user_header.txt', 1, 'DEFINE'),
        StringHit('user_header.txt', 2, 'DEFINE'),
    )
    warning = rules.format_password_warning(hits)
    assert 'private' not in warning and '846291' not in warning and '1234' not in warning
    assert 'passwords' in warning and f'{key}:14' in warning and 'And 2 more.' in warning
    full_warning = rules.format_password_warning(hits, limit=20)
    assert 'user_header.txt:1' in full_warning and 'user_header.txt:2' in full_warning and 'private' not in full_warning
    assert rules.scan_script_blobs(
        {
            'profile_Work/key1.txt': b'DEFINE DONE END_REM\nREM_BLOCK\nDONE\nSTRING synthetic_pw\n',
            'profile_Work/key2.txt': b'STRING_BLOCK\nsecret\nEND_STRING // end\nDELAY 10\n',
        }
    ).hits == (
        StringHit('profile_Work/key1.txt', 1, 'DEFINE'),
        StringHit('profile_Work/key1.txt', 4, 'STRING'),
        StringHit('profile_Work/key2.txt', 1, 'STRING_BLOCK'),
    )
    assert rules.scan_script_blobs({'profile_Work/key1.txt': b'STRING secret\n\xff\xfe'}) == rules.ScriptScan(
        (StringHit('profile_Work/key1.txt', 1, 'STRING'),), ('profile_Work/key1.txt',)
    )
    for encoding in ('utf-16-le', 'utf-16-be'):
        raw = 'STRING secret\n'.encode(encoding)
        scan = rules.scan_script_blobs({'profile_Work/key1.txt': raw})
        assert scan.needs_warning
        assert scan.unreadable == ('profile_Work/key1.txt',)
    nul_scan = rules.scan_script_blobs({'user_header.txt': b'DELAY 10\x00\n'})
    assert nul_scan.needs_warning and nul_scan.unreadable == ('user_header.txt',)
    bad_warning = rules.format_password_warning((), unreadable=('profile_Work/key1.txt',))
    assert 'unreadable UTF-8' in bad_warning and 'profile_Work/key1.txt' in bad_warning


def test_password_warning_catches_printable_key_sequences_and_ignores_shortcuts() -> None:
    must_warn = {
        'keypad_pin': 'KP_8\nKP_4\nKP_6\nKP_2\nKP_9\nKP_1\nKP_ENTER\n',
        'single_line_keypad': 'KP_8 KP_4 KP_6 KP_2\n',
        'keydown_pin': 'KEYDOWN 8\nKEYUP 8\nKEYDOWN 4\nKEYUP 4\nKEYDOWN 6\nKEYUP 6\nKEYDOWN ENTER\nKEYUP ENTER\n',
        'keydown_call_pin': "KEYDOWN('8')\nKEYUP('8')\nKEYDOWN('4')\nKEYUP('4')\nKEYDOWN('6')\nKEYUP('6')\n",
        'keydown_call_single': "KEYDOWN('1')\n",
        'keydown_call_escaped': "KEYDOWN('\\x34')\n",
        'keydown_call_semicolon': "KEYDOWN('a'); KEYDOWN('b'); KEYDOWN('c')\n",
        'keydown_call_code': 'KEYDOWN(0x0138)\n',
        'keydown_call_var': 'VAR x = 0x0138\nKEYDOWN(x)\n',
        'keydown_letters': 'KEYDOWN a\nKEYUP a\nKEYDOWN b\nKEYUP b\nKEYDOWN c\nKEYUP c\n',
        'shift_lines': 'SHIFT a\nRSHIFT 1\nSHIFT !\n',
        'shift_combo': 'SHIFT a b c\n',
        'inject_mod_pin': 'INJECT_MOD KP_1\nINJECT_MOD KP_2\nINJECT_MOD KP_3\n',
        'repeat_keypad': 'KP_1\nREPEAT 2\n',
        'repeat_after_comment': 'KP_1\n// hold\nREPEAT 2\n',
        'repeat_after_rem_block': 'KP_1\nREM_BLOCK\nnote\nEND_REM\nREPEAT 2\n',
        'repeat_after_delay': 'KP_1\nDELAY 50\nREPEAT 5\n',
        'repeat_after_inject_mod': 'KP_1\nINJECT_MOD REPEAT 2\n',
        'repeat_var': 'KP_1\nREPEAT $n\n',
        'while_loop_key': 'VAR i = 0\nWHILE i < 4\nKP_1\ni = i + 1\nEND_WHILE\n',
        'while_after_inject_mod': 'KP_1\nINJECT_MOD WHILE 1\nEND_WHILE\n',
        'fun_key': 'FUN tap()\nKEYDOWN 5\nKEYUP 5\nEND_FUN\ntap()\ntap()\ntap()\n',
        'function_key': 'FUNCTION tap()\nKP_5\nEND_FUNCTION\n',
        'loop_blocks_pin': 'LOOP0:\nKP_1\nLOOP1:\nKP_2\nLOOP2:\nKP_3\n',
        'enter_combo_pin': 'ENTER 1 2 3\n',
        'shift_slash_repeat': 'SHIFT /\nREPEAT 2\n',
        'keydown_space_repeat': 'KEYDOWN SPACE\nREPEAT 2\n',
        'inject_mod_repeat': 'INJECT_MOD KP_1\nREPEAT 2\n',
        'hidtx_raw': 'HIDTX 1\n',
        'puts_raw': 'PUTS 65\n',
        'euro_keydown': 'KEYDOWN €\nKEYUP €\nKEYDOWN €\nKEYUP €\nKEYDOWN €\nKEYUP €\n',
    }
    for name, script in must_warn.items():
        skipped = rules.scan_script_blobs({'profile_Work/notes.txt': script.encode('utf-8')})
        assert not skipped.needs_warning
        scan = rules.scan_script_blobs({'profile_Work/key1.txt': script.encode('utf-8')})
        assert scan.needs_warning, f'expected warning for {name}'
        warning = rules.format_password_warning(scan.hits, unreadable=scan.unreadable)
        assert 'KP_8' not in warning and '846291' not in warning

    must_not_warn = {
        'ctrl_copy': 'CTRL c\n',
        'inject_mod_ctrl_copy': 'INJECT_MOD CTRL c\n',
        'gui_run': 'GUI r\n',
        'alt_f4': 'ALT F4\n',
        'ctrl_shift_paste': 'CTRL SHIFT v\n',
        'command_space': 'COMMAND SPACE\n',
        'nav_and_media': 'UP\nDOWN\nLEFT\nRIGHT\nENTER\nTAB\nBACKSPACE\nF1\nF12\nLMOUSE\nMK_VOLUP\n',
        'single_space': 'SPACE\n',
        'keydown_shortcut': 'KEYDOWN CTRL\nKEYDOWN c\nKEYUP c\nKEYUP CTRL\n',
        'repeat_delay': 'DELAY 50\nREPEAT 5\n',
        'while_shortcut': 'WHILE 1\nCTRL c\nDELAY 100\nEND_WHILE\n',
        'oled_print': 'OLED_PRINT Copy\nOLED_UPDATE\n',
        'random_chars': 'RANDOM_NUMBER\nRANDOM_LETTER\nRANDOM_CHAR\n',
    }
    for name, script in must_not_warn.items():
        scan = rules.scan_script_blobs({'profile_Work/key1.txt': script.encode('utf-8')})
        assert not scan.needs_warning, f'unexpected warning for {name}: {scan}'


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
        '1 A. N... 000000 100644 100644 000000 aaa new file\n'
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
        ('conflict here', 'new file', 'path with spaces', 'profile A/key1.txt'),
        True,
        (),
        ('path with spaces', 'profile A/key1.txt'),
        False,
        ('profile A/key1.txt',),
        ('path with spaces', 'tracked.dsb'),
        (),
    )
    filtered = rules.parse_porcelain_v2(
        '# branch.head main\n'
        '1 .M N... 100644 100644 100644 a a clean_lf.txt\n'
        '1 .M N... 100644 100755 100644 a a mode_changed.txt\n'
        '1 MM N... 100644 100644 100644 a b staged_lf.txt\n'
        '1 MM N... 100644 100644 100644 a b real_partial.txt\n'
        '1 .M S... 160000 160000 160000 a a submod\n',
        unchanged_worktree=('clean_lf.txt', 'mode_changed.txt', 'staged_lf.txt', 'submod'),
    )
    assert filtered.changed_files == ('mode_changed.txt', 'real_partial.txt', 'staged_lf.txt', 'submod')
    assert filtered.partially_staged == ('real_partial.txt',)
    assert filtered.stat_only_paths == ('clean_lf.txt',)
    assert rules.parse_git_version('git version 2.25.1') == (2, 25, 1)
    assert rules.parse_git_version('git version 2.26.0') == rules.MIN_GIT_VERSION
    assert rules.parse_git_version('git version 2.47.1.windows.2') == (2, 47, 1)
    assert rules.parse_git_version('invalid') is None
    assert rules.parse_porcelain_v2('# branch.oid (initial)\0# branch.head main\0').unborn
    assert rules.parse_porcelain_v2('# branch.head (detached)\n').detached
    missing_ab = rules.parse_porcelain_v2('# branch.oid abc123\0# branch.head main\0# branch.upstream origin/main\0')
    assert missing_ab.upstream == 'origin/main' and missing_ab.upstream_missing
    unborn_missing = rules.parse_porcelain_v2(
        '# branch.oid (initial)\0# branch.head main\0# branch.upstream origin/main\0'
    )
    assert not unborn_missing.upstream_missing
    partial = rules.parse_porcelain_v2(
        '# branch.head main\n'
        '1 MM N... 100644 100644 100644 a b notes.txt\n'
        '1 AD N... 000000 100644 000000 000000 b state_dpp.sps\n'
        '1 AM N... 000000 100644 100644 000000 b key1.dsb\n'
        '1 .A N... 000000 000000 100644 000000 000000 intent.txt\n'
        '1 .D N... 100644 100644 000000 a a old.txt\n'
        '1 D. N... 100644 000000 000000 a 000000 kept.txt\n'
        '1 D. N... 100644 000000 000000 a 000000 build.dsb\n'
        '? kept.txt\n? build.dsb\n'
    )
    assert partial.partially_staged == ('kept.txt', 'key1.dsb', 'notes.txt', 'state_dpp.sps')
    assert partial.worktree_changed == ('intent.txt', 'kept.txt', 'notes.txt', 'old.txt')
    non_ascii_pair = rules.parse_porcelain_v2(
        '# branch.head main\n'
        '1 D. N... 100644 000000 000000 a 000000 profile_Strasse/key1.txt\n'
        '? profile_Straße/key1.txt\n'
    )
    assert non_ascii_pair.partially_staged == ()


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
    assert rules.incoming_profile_deletes(
        [('D', 'profile_Strasse/config.txt'), ('A', 'profile_Straße/config.txt')],
        ['profile_Strasse'],
        '',
        ['profile_Straße'],
    ) == ('Strasse',)
    assert rules.incoming_protected_hits([('M', 'profile_Strasse/key3.txt')], {'profile_Straße/key3.txt'}, '') == ()
    assert rules.incoming_profile_deletes([('D', 'Straße/profile_Desk/config.txt')], ['profile_Desk'], 'Strasse/') == ()
    assert rules.incoming_protected_hits(changes, {'profile_X', 'header.txt'}, 'pads/A/') == (
        'header.txt',
        'profile_X/key1.txt',
    )
    assert rules.parse_name_status('R100\0old\0new\0M\0tab\tname\0') == (('D', 'old'), ('A', 'new'), ('M', 'tab\tname'))
