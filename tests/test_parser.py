import pytest

from sheet.parser import (
    BinOp,
    Call,
    Cell,
    Negate,
    Number,
    ParseError,
    Range,
    Text,
    parse,
    parse_formula,
)
from sheet.tokenizer import Kind, Token, TokenizeError


def n(value):
    return Number(float(value))


def test_single_values():
    assert parse_formula("42") == n(42)
    assert parse_formula('"hi"') == Text("hi")
    assert parse_formula("B2") == Cell("B2")
    assert parse_formula("A1:B3") == Range("A1", "B3")


def test_parse_accepts_a_token_list():
    assert parse([Token(Kind.NUMBER, 1.0)], end_pos=1) == n(1)


def test_multiplication_binds_tighter_than_addition():
    assert parse_formula("2+3*4") == BinOp("+", n(2), BinOp("*", n(3), n(4)))
    assert parse_formula("2*3+4") == BinOp("+", BinOp("*", n(2), n(3)), n(4))


def test_subtraction_is_left_associative():
    assert parse_formula("10-4-3") == BinOp("-", BinOp("-", n(10), n(4)), n(3))


def test_division_is_left_associative():
    assert parse_formula("8/4/2") == BinOp("/", BinOp("/", n(8), n(4)), n(2))


def test_mixed_additive_chain_is_left_associative():
    assert parse_formula("1-2+3") == BinOp("+", BinOp("-", n(1), n(2)), n(3))


def test_parentheses_override_precedence():
    assert parse_formula("(2+3)*4") == BinOp("*", BinOp("+", n(2), n(3)), n(4))
    assert parse_formula("10-(4-3)") == BinOp("-", n(10), BinOp("-", n(4), n(3)))
    assert parse_formula("((7))") == n(7)


def test_unary_minus_binds_tighter_than_multiplication():
    assert parse_formula("-2*3") == BinOp("*", Negate(n(2)), n(3))
    assert parse_formula("2*-3") == BinOp("*", n(2), Negate(n(3)))


def test_unary_minus_forms():
    assert parse_formula("--5") == Negate(Negate(n(5)))
    assert parse_formula("2--3") == BinOp("-", n(2), Negate(n(3)))
    assert parse_formula("-(1+2)") == Negate(BinOp("+", n(1), n(2)))
    assert parse_formula("-A1") == Negate(Cell("A1"))


def test_comparison_is_lowest_precedence():
    assert parse_formula("1+2<4") == BinOp("<", BinOp("+", n(1), n(2)), n(4))
    assert parse_formula("A1*2>=B1-1") == BinOp(
        ">=", BinOp("*", Cell("A1"), n(2)), BinOp("-", Cell("B1"), n(1))
    )


def test_comparison_is_left_associative():
    assert parse_formula("1<2=3") == BinOp("=", BinOp("<", n(1), n(2)), n(3))


@pytest.mark.parametrize("op", ["=", "<>", "<", ">", "<=", ">="])
def test_every_comparison_operator(op):
    assert parse_formula(f"A1{op}B1") == BinOp(op, Cell("A1"), Cell("B1"))


def test_arithmetic_with_cells():
    assert parse_formula("A1*(B2+3)") == BinOp(
        "*", Cell("A1"), BinOp("+", Cell("B2"), n(3))
    )


def test_function_call_with_range():
    assert parse_formula("SUM(A1:A3)") == Call("SUM", (Range("A1", "A3"),))


def test_function_call_with_mixed_arguments():
    assert parse_formula("SUM(A1:A2,10,B5)") == Call(
        "SUM", (Range("A1", "A2"), n(10), Cell("B5"))
    )


def test_function_arguments_are_full_expressions():
    assert parse_formula("MAX(A1+1,B1*2)") == Call(
        "MAX",
        (BinOp("+", Cell("A1"), n(1)), BinOp("*", Cell("B1"), n(2))),
    )


def test_if_with_text_branches():
    assert parse_formula('IF(A1>=10,"pass","fail")') == Call(
        "IF", (BinOp(">=", Cell("A1"), n(10)), Text("pass"), Text("fail"))
    )


def test_nested_functions():
    assert parse_formula("SUM(MAX(A1:A3),MIN(B1,B2))") == Call(
        "SUM",
        (
            Call("MAX", (Range("A1", "A3"),)),
            Call("MIN", (Cell("B1"), Cell("B2"))),
        ),
    )


def test_nested_if_chain():
    assert parse_formula('IF(A1>=90,"A",IF(A1>=80,"B","F"))') == Call(
        "IF",
        (
            BinOp(">=", Cell("A1"), n(90)),
            Text("A"),
            Call(
                "IF",
                (BinOp(">=", Cell("A1"), n(80)), Text("B"), Text("F")),
            ),
        ),
    )


def test_function_result_in_arithmetic():
    assert parse_formula("AVERAGE(A1:A5)*COUNT(A1:A5)") == BinOp(
        "*",
        Call("AVERAGE", (Range("A1", "A5"),)),
        Call("COUNT", (Range("A1", "A5"),)),
    )


def test_whitespace_does_not_change_the_tree():
    assert parse_formula(" 2 + 3 * 4 ") == parse_formula("2+3*4")


def test_lowercase_input_parses_to_uppercase_names():
    assert parse_formula("sum(a1:a2)") == Call("SUM", (Range("A1", "A2"),))


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1+2*3", set()),
        ('"A1"', set()),
        ("A1", {"A1"}),
        ("A1*(B2+3)", {"A1", "B2"}),
        ("A1+A1*A1", {"A1"}),
        ("-C3", {"C3"}),
        ("A1:B3", {"A1", "A2", "A3", "B1", "B2", "B3"}),
        ("B3:A1", {"A1", "A2", "A3", "B1", "B2", "B3"}),
        ("A1:A1", {"A1"}),
        ("Z1:AA2", {"Z1", "Z2", "AA1", "AA2"}),
        ("SUM(A1:A2,10,B5)", {"A1", "A2", "B5"}),
        ("SUM(MAX(A1:A2),MIN(A2,C1))", {"A1", "A2", "C1"}),
        ("IF(A1>0,B1,C1)", {"A1", "B1", "C1"}),
    ],
)
def test_cells_referenced(text, expected):
    assert parse_formula(text).cells() == expected


def test_range_ordered_cells_are_row_major():
    assert Range("B2", "A1").ordered_cells() == ["A1", "B1", "A2", "B2"]
    assert Range("Z1", "AA2").ordered_cells() == ["Z1", "AA1", "Z2", "AA2"]


def test_cells_of_a_hand_built_tree():
    tree = BinOp("+", Call("SUM", (Range("A1", "A2"),)), Negate(Cell("C9")))
    assert tree.cells() == {"A1", "A2", "C9"}


@pytest.mark.parametrize(
    "text, pos, fragment",
    [
        ("1.2.3", 3, "Unexpected number 0.3"),
        ("1 2", 2, "Unexpected number 2"),
        ("A1 B1", 3, "Unexpected cell B1"),
        ("A1(1)", 2, "Unexpected '('"),
        ("1:2", 1, "Unexpected ':'"),
        ("(1+2))", 5, "Unexpected ')'"),
        ("(1+2", 4, "Expected ')' but found end of input"),
        ("(1+2 3)", 5, "Expected ')' but found number 3"),
        ("1+", 2, "Expected a value but found end of input"),
        ("1 +", 3, "Expected a value but found end of input"),
        ("2*", 2, "Expected a value but found end of input"),
        ("-", 1, "Expected a value but found end of input"),
        ("1+*2", 2, "Expected a value but found '*'"),
        ("*2", 0, "Expected a value but found '*'"),
        ("+5", 0, "Expected a value but found '+'"),
        ("", 0, "Expected a value but found end of input"),
        ("()", 1, "Expected a value but found ')'"),
        ("1+()", 3, "Expected a value but found ')'"),
        (")", 0, "Expected a value but found ')'"),
        ("SUM()", 4, "Expected a value but found ')'"),
        ("SUM(1,)", 6, "Expected a value but found ')'"),
        ("SUM(,1)", 4, "Expected a value but found ','"),
        ("SUM(1", 5, "Expected ',' or ')' but found end of input"),
        ("SUM(1 2)", 6, "Expected ',' or ')' but found number 2"),
        ("SUM", 3, "Expected '(' after function name SUM but found end of input"),
        ("SUM 1", 4, "Expected '(' after function name SUM but found number 1"),
        ("A1:", 3, "Expected a cell after ':' but found end of input"),
        ("A1:5", 3, "Expected a cell after ':' but found number 5"),
        ("A1:SUM", 3, "Expected a cell after ':' but found function SUM"),
        ("1<", 2, "Expected a value but found end of input"),
        ("1=<2", 2, "Expected a value but found '<'"),
    ],
)
def test_malformed_input_raises_parse_error_with_position(text, pos, fragment):
    with pytest.raises(ParseError) as info:
        parse_formula(text)
    assert fragment in str(info.value)
    assert f"position {pos}" in str(info.value)
    assert info.value.pos == pos


def test_tokenizer_errors_propagate_from_parse_formula():
    with pytest.raises(TokenizeError):
        parse_formula("1 # 2")
