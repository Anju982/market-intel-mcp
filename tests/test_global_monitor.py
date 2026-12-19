from app.core.osint.global_monitor import _ensure_parenthesized_or_query


def test_bare_or_query_gets_wrapped():
    assert _ensure_parenthesized_or_query("conflict OR protest OR military") == "(conflict OR protest OR military)"


def test_already_parenthesized_query_is_untouched():
    query = "(conflict OR protest)"
    assert _ensure_parenthesized_or_query(query) == query


def test_query_without_or_is_untouched():
    assert _ensure_parenthesized_or_query("conflict") == "conflict"
