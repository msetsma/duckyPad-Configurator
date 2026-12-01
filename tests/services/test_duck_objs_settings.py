"""Characterize duck_objs.dp_global_settings, including the B35 fix (no shared mutable defaults)."""

from duck_objs import dp_global_settings


def test_defaults_are_empty_lists() -> None:
    settings = dp_global_settings()
    assert settings.user_header_line_list == []
    assert settings.stdlib_line_list == []


def test_default_lists_are_fresh_per_instance_b35() -> None:
    # B35 fixed: the defaults were two list objects shared by every default-built
    # instance (the function's __defaults__); each instance now gets its own lists.
    first = dp_global_settings()
    second = dp_global_settings()
    assert first.user_header_line_list is not second.user_header_line_list
    assert first.stdlib_line_list is not second.stdlib_line_list
    assert first.user_header_line_list is not first.stdlib_line_list
    first.user_header_line_list.append('DEFINE X 1')
    first.stdlib_line_list.append('FUN A()')
    assert dp_global_settings().user_header_line_list == []
    assert dp_global_settings().stdlib_line_list == []
    assert second.user_header_line_list == []
    assert second.stdlib_line_list == []


def test_explicit_lists_are_stored_by_reference() -> None:
    header = ['DEFINE X 1']
    stdlib = ['FUN A()', 'END_FUN']
    settings = dp_global_settings(user_header_line_list=header, stdlib_line_list=stdlib)
    assert settings.user_header_line_list is header
    assert settings.stdlib_line_list is stdlib


def test_explicit_empty_lists_are_stored_by_reference() -> None:
    header: list[str] = []
    stdlib: list[str] = []
    settings = dp_global_settings(user_header_line_list=header, stdlib_line_list=stdlib)
    assert settings.user_header_line_list is header
    assert settings.stdlib_line_list is stdlib
