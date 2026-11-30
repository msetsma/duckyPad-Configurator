"""Characterize duck_objs.dp_global_settings, including B35 (shared mutable defaults)."""

from duck_objs import dp_global_settings


def test_defaults_are_empty_lists() -> None:
    settings = dp_global_settings()
    assert settings.user_header_line_list == []
    assert settings.stdlib_line_list == []


def test_default_lists_are_shared_between_instances_b35() -> None:
    # B35: mutable default args; every default-built instance aliases the same
    # two list objects, which are the function's __defaults__.
    first = dp_global_settings()
    second = dp_global_settings()
    defaults = dp_global_settings.__init__.__defaults__
    assert defaults is not None
    assert first.user_header_line_list is second.user_header_line_list
    assert first.stdlib_line_list is second.stdlib_line_list
    assert first.user_header_line_list is defaults[0]
    assert first.stdlib_line_list is defaults[1]
    assert first.user_header_line_list is not first.stdlib_line_list


def test_explicit_lists_are_stored_by_reference() -> None:
    header = ['DEFINE X 1']
    stdlib = ['FUN A()', 'END_FUN']
    settings = dp_global_settings(user_header_line_list=header, stdlib_line_list=stdlib)
    assert settings.user_header_line_list is header
    assert settings.stdlib_line_list is stdlib


def test_positional_argument_order() -> None:
    header = ['h']
    stdlib = ['s']
    settings = dp_global_settings(header, stdlib)
    assert settings.user_header_line_list is header
    assert settings.stdlib_line_list is stdlib
