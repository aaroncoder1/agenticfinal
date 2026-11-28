import pytest

from sheet.tokenizer import Kind as K
from sheet.tokenizer import Token, TokenizeError, tokenize


def test_empty_and_whitespace_only():
    assert tokenize("") == []
    assert tokenize("   \t ") == []


@pytest.mark.parametrize(
    "text, value",
    [("42", 42.0), ("3.14", 3.14), (".5", 0.5), ("5.", 5.0), ("1E3", 1000.0), ("2e-2", 0.02)],
)
def test_numbers(text, value):
    assert tokenize(text) == [Token(K.NUMBER, value)]


def test_negative_number_is_operator_then_number():
    assert tokenize("-5") == [Token(K.OP, "-"), Token(K.NUMBER, 5.0)]


@pytest.mark.parametrize(
    "text, value", [("A1", "A1"), ("b12", "B12"), ("AA10", "AA10"), ("Z999", "Z999")]
)
def test_cell_refs_are_uppercased(text, value):
    assert tokenize(text) == [Token(K.CELL, value)]


def test_range_is_cell_colon_cell():
    assert tokenize("A1:A10") == [
        Token(K.CELL, "A1"),
        Token(K.COLON, ":"),
        Token(K.CELL, "A10"),
    ]


@pytest.mark.parametrize("name", ["SUM", "AVERAGE", "MIN", "MAX", "COUNT", "IF"])
def test_function_names(name):
    assert tokenize(name) == [Token(K.FUNC, name)]
    assert tokenize(name.lower()) == [Token(K.FUNC, name)]


def test_all_operators():
    assert tokenize("+ - * / = <> < > <= >=") == [
        Token(K.OP, "+"),
        Token(K.OP, "-"),
        Token(K.OP, "*"),
        Token(K.OP, "/"),
        Token(K.OP, "="),
        Token(K.OP, "<>"),
        Token(K.OP, "<"),
        Token(K.OP, ">"),
        Token(K.OP, "<="),
        Token(K.OP, ">="),
    ]


def test_two_character_operators_are_not_split():
    assert tokenize("A1<=B1") == [Token(K.CELL, "A1"), Token(K.OP, "<="), Token(K.CELL, "B1")]
    assert tokenize("1<>2") == [Token(K.NUMBER, 1.0), Token(K.OP, "<>"), Token(K.NUMBER, 2.0)]
    assert tokenize("<>=") == [Token(K.OP, "<>"), Token(K.OP, "=")]


def test_parens_and_commas():
    assert tokenize("(1,2)") == [
        Token(K.LPAREN, "("),
        Token(K.NUMBER, 1.0),
        Token(K.COMMA, ","),
        Token(K.NUMBER, 2.0),
        Token(K.RPAREN, ")"),
    ]


def test_quoted_text():
    assert tokenize('"hello"') == [Token(K.TEXT, "hello")]
    assert tokenize('""') == [Token(K.TEXT, "")]
    assert tokenize('"a + b (1,2)"') == [Token(K.TEXT, "a + b (1,2)")]


def test_doubled_quote_is_escaped_quote():
    assert tokenize('"say ""hi"""') == [Token(K.TEXT, 'say "hi"')]


def test_extra_spaces_are_ignored():
    assert tokenize("  1  +   2  ") == [Token(K.NUMBER, 1.0), Token(K.OP, "+"), Token(K.NUMBER, 2.0)]
    assert tokenize("SUM ( A1 : A3 )") == [
        Token(K.FUNC, "SUM"),
        Token(K.LPAREN, "("),
        Token(K.CELL, "A1"),
        Token(K.COLON, ":"),
        Token(K.CELL, "A3"),
        Token(K.RPAREN, ")"),
    ]
    assert tokenize("1\t+\n2") == [Token(K.NUMBER, 1.0), Token(K.OP, "+"), Token(K.NUMBER, 2.0)]


def test_arithmetic_formula():
    assert tokenize("A1*(B2+3)") == [
        Token(K.CELL, "A1"),
        Token(K.OP, "*"),
        Token(K.LPAREN, "("),
        Token(K.CELL, "B2"),
        Token(K.OP, "+"),
        Token(K.NUMBER, 3.0),
        Token(K.RPAREN, ")"),
    ]


def test_if_formula():
    assert tokenize('IF(A1>=10,"pass","fail")') == [
        Token(K.FUNC, "IF"),
        Token(K.LPAREN, "("),
        Token(K.CELL, "A1"),
        Token(K.OP, ">="),
        Token(K.NUMBER, 10.0),
        Token(K.COMMA, ","),
        Token(K.TEXT, "pass"),
        Token(K.COMMA, ","),
        Token(K.TEXT, "fail"),
        Token(K.RPAREN, ")"),
    ]


def test_aggregate_with_range_and_extra_arg():
    assert tokenize("SUM(A1:A2,10,B5)") == [
        Token(K.FUNC, "SUM"),
        Token(K.LPAREN, "("),
        Token(K.CELL, "A1"),
        Token(K.COLON, ":"),
        Token(K.CELL, "A2"),
        Token(K.COMMA, ","),
        Token(K.NUMBER, 10.0),
        Token(K.COMMA, ","),
        Token(K.CELL, "B5"),
        Token(K.RPAREN, ")"),
    ]


def test_positions_are_recorded_but_not_compared():
    tokens = tokenize("A1 + 22")
    assert [t.pos for t in tokens] == [0, 3, 5]
    assert Token(K.NUMBER, 22.0, pos=5) == Token(K.NUMBER, 22.0, pos=99)


@pytest.mark.parametrize(
    "text, pos, fragment",
    [
        ("1 # 2", 2, "Unexpected character '#'"),
        ("1 != 2", 2, "Unexpected character '!'"),
        ("$A$1", 0, "Unexpected character '$'"),
        ("'abc'", 0, "Unexpected character \"'\""),
        ("A1 & B1", 3, "Unexpected character '&'"),
        ("1 + .", 4, "Unexpected character '.'"),
        ('"abc', 0, "Unterminated text"),
        ('1 + "abc', 4, "Unterminated text"),
        ("FOO(1)", 0, "Unknown name 'FOO'"),
        ("A1B", 0, "Unknown name 'A1B'"),
        ("A + 1", 0, "Unknown name 'A'"),
        ("3x", 1, "Unknown name 'x'"),
    ],
)
def test_unrecognized_input_raises_clear_error(text, pos, fragment):
    with pytest.raises(TokenizeError) as info:
        tokenize(text)
    assert fragment in str(info.value)
    assert f"position {pos}" in str(info.value)
    assert info.value.pos == pos
