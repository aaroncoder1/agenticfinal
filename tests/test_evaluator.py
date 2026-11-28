import math

import pytest

from sheet.evaluator import CYCLE, DIV0, NA, VALUE, CellError, evaluate
from sheet.parser import Call, Cell, Number, parse_formula

NUMS = {"A1": 4.0, "A2": 8.0, "A3": 15.0, "A4": 16.0, "A5": 23.0}
MIXED = {"B1": 1.0, "B2": "x", "B4": 3.0, "B5": 5.5}


def ev(text, cells=None):
    cells = cells or {}
    return evaluate(parse_formula(text), lambda ref: cells.get(ref))


def test_values_pass_through():
    assert ev("42") == 42.0
    assert ev('"hi"') == "hi"
    assert ev("A1", {"A1": 7.0}) == 7.0
    assert ev("A1", {"A1": "hello"}) == "hello"
    assert ev("A1", {"A1": DIV0}) is DIV0


def test_reference_to_blank_cell_is_blank():
    assert ev("B4") is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2+3*4", 14.0),
        ("10-4-3", 3.0),
        ("-2*3", -6.0),
        ("(2+3)*4", 20.0),
        ("8/4/2", 1.0),
        ("7/2", 3.5),
        ("2--3", 5.0),
        ("-(1+2)", -3.0),
        ("--5", 5.0),
        ("((1+2)*(3+4))/7", 3.0),
    ],
)
def test_arithmetic(text, expected):
    assert ev(text) == expected


def test_float_arithmetic_is_ieee():
    assert ev("0.1+0.2") == pytest.approx(0.3)
    assert ev("1/3") == pytest.approx(0.3333333333)


def test_arithmetic_never_returns_negative_zero():
    for text in ["0*-5", "-0", "0/-5", "-(5-5)"]:
        assert math.copysign(1.0, ev(text)) == 1.0


def test_arithmetic_with_cells():
    assert ev("A1*(B2+3)", {"A1": 2.0, "B2": 4.0}) == 14.0


def test_blank_cells_count_as_zero_in_arithmetic():
    assert ev("B4+1") == 1.0
    assert ev("B4*5") == 0.0
    assert ev("B4+C4") == 0.0
    assert ev("-B4") == 0.0


def test_booleans_are_numbers_in_arithmetic():
    assert ev("(1>0)+1") == 2.0
    assert ev("(1<0)+1") == 1.0


def test_text_in_arithmetic_is_a_value_error():
    assert ev("A1+1", {"A1": "hello"}) is VALUE
    assert ev("1*A1", {"A1": "hello"}) is VALUE
    assert ev("-A1", {"A1": "hello"}) is VALUE


@pytest.mark.parametrize("text", ["1/0", "0/0", "5/(3-3)", "A1/B1", "A1/(B1-B1)"])
def test_division_by_zero(text):
    assert ev(text, {"A1": 10.0, "B1": 0.0}) is DIV0


def test_division_by_blank_is_division_by_zero():
    assert ev("5/B4") is DIV0


def test_zero_divided_by_nonzero_is_fine():
    assert ev("0/5") == 0.0


@pytest.mark.parametrize(
    "text, expected",
    [
        ("3>2", True),
        ("2>3", False),
        ("3<2", False),
        ("2<3", True),
        ("2>=2", True),
        ("2<=1", False),
        ("2=2", True),
        ("2<>2", False),
        ("2<>3", True),
        ("1+1=2", True),
    ],
)
def test_numeric_comparisons_return_booleans(text, expected):
    assert ev(text) is expected


def test_text_comparisons():
    assert ev('"a"="a"') is True
    assert ev('"a"="A"') is True
    assert ev('"a"<>"b"') is True
    assert ev('"apple"<"banana"') is True
    assert ev('"b"<="a"') is False


def test_mixed_type_comparisons():
    assert ev('1="1"') is False
    assert ev('1<>"1"') is True
    assert ev('1<"a"') is True


def test_blank_comparisons():
    assert ev("B4>0") is False
    assert ev("B4=0") is True
    assert ev('B4=""') is True
    assert ev("B4=C4") is True
    assert ev("B4<1") is True


def test_comparison_uses_lowest_precedence():
    assert ev("1+2<4") is True
    assert ev("2*3>=7") is False


@pytest.mark.parametrize(
    "text, expected",
    [
        ("SUM(A1:A5)", 66.0),
        ("AVERAGE(A1:A5)", 13.2),
        ("MIN(A1:A5)", 4.0),
        ("MAX(A1:A5)", 23.0),
        ("COUNT(A1:A5)", 5.0),
    ],
)
def test_aggregates_over_numeric_range(text, expected):
    assert ev(text, NUMS) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("SUM(B1:B5)", 9.5),
        ("AVERAGE(B1:B5)", 9.5 / 3),
        ("MIN(B1:B5)", 1.0),
        ("MAX(B1:B5)", 5.5),
        ("COUNT(B1:B5)", 3.0),
    ],
)
def test_text_and_blank_cells_in_ranges_are_skipped(text, expected):
    assert ev(text, MIXED) == pytest.approx(expected)


def test_aggregates_with_multiple_arguments():
    cells = {**NUMS, **MIXED}
    assert ev("SUM(A1:A2,10,B5)", cells) == 27.5
    assert ev("MAX(A1:A5,100)", cells) == 100.0
    assert ev("MIN(7,3,9)") == 3.0
    assert ev("SUM(A1,A2,A3)", cells) == 27.0
    assert ev("COUNT(A1:A2,5,B1)", cells) == 4.0


def test_two_dimensional_and_reversed_ranges():
    cells = {**NUMS, **MIXED}
    assert ev("SUM(A1:B5)", cells) == 75.5
    assert ev("SUM(A5:A1)", cells) == 66.0
    assert ev("SUM(A1:A1)", cells) == 4.0


def test_aggregate_results_in_arithmetic():
    assert ev("AVERAGE(A1:A5)*COUNT(A1:A5)", NUMS) == pytest.approx(66.0)


def test_empty_range():
    assert ev("SUM(E1:E5)") == 0.0
    assert ev("COUNT(E1:E5)") == 0.0
    assert ev("MAX(E1:E5)") == 0.0
    assert ev("MIN(E1:E5)") == 0.0
    assert ev("AVERAGE(E1:E5)") is DIV0


def test_average_ignores_blank_cell():
    assert ev("AVERAGE(B3:D3)", {"B3": 60.0, "C3": 55.0}) == 57.5


def test_booleans_in_ranges_are_skipped_but_direct_booleans_count():
    assert ev("SUM(A1:A2)", {"A1": True, "A2": 2.0}) == 2.0
    assert ev("SUM(1>0,2)") == 3.0


def test_single_cell_arguments_behave_like_ranges():
    assert ev("SUM(A1)", {"A1": "text"}) == 0.0
    assert ev("SUM(A1)") == 0.0
    assert ev("AVERAGE(A1)") is DIV0
    assert ev("COUNT(A1)", {"A1": DIV0}) == 0.0


def test_direct_text_argument_is_a_value_error_except_for_count():
    assert ev('SUM("a")') is VALUE
    assert ev('MAX(1,"a")') is VALUE
    assert ev('COUNT("a")') == 0.0


def test_errors_in_ranges_propagate_except_for_count():
    cells = {"C1": DIV0, "D1": 0.0}
    assert ev("SUM(C1:D1)", cells) is DIV0
    assert ev("AVERAGE(C1:D1)", cells) is DIV0
    assert ev("MAX(C1:D1)", cells) is DIV0
    assert ev("MIN(C1:D1)", cells) is DIV0
    assert ev("COUNT(C1:D1)", cells) == 1.0


def test_first_error_in_a_range_is_row_major():
    cells = {"A1": 1.0, "B1": CYCLE, "A2": DIV0}
    assert ev("SUM(A1:B2)", cells) is CYCLE


def test_errors_in_direct_arguments_propagate_except_for_count():
    assert ev("SUM(1/0)") is DIV0
    assert ev("SUM(1,2,1/0)") is DIV0
    assert ev("COUNT(1/0)") == 0.0
    assert ev("COUNT(1,1/0,2)") == 2.0


def test_errors_propagate_through_operators():
    cells = {"C1": DIV0}
    assert ev("C1+1", cells) is DIV0
    assert ev("C1*0", cells) is DIV0
    assert ev("-C1", cells) is DIV0
    assert ev("(C1+1)*2", cells) is DIV0
    assert ev("C1>0", cells) is DIV0
    assert ev("1/C1", cells) is DIV0


def test_leftmost_error_wins():
    cells = {"A1": DIV0, "B1": CYCLE}
    assert ev("A1+B1", cells) is DIV0
    assert ev("B1+A1", cells) is CYCLE


def test_error_beats_type_error_on_the_other_side():
    assert ev("A1+B1", {"A1": "text", "B1": DIV0}) is DIV0


def test_range_as_a_plain_value_is_an_error():
    cells = dict(NUMS)
    assert ev("A1:A3", cells) is VALUE
    assert ev("A1:A3+1", cells) is VALUE
    assert ev("-A1:A3", cells) is VALUE
    assert ev("A1:A3>1", cells) is VALUE
    assert ev("IF(A1:A3,1,2)", cells) is VALUE
    assert ev("IF(1>0,A1:A3,2)", cells) is VALUE


def test_if_picks_a_branch():
    assert ev("IF(1>0,1,2)") == 1.0
    assert ev("IF(1<0,1,2)") == 2.0
    assert ev('IF(A1>B1,"yes","no")', {"A1": 10.0, "B1": 5.0}) == "yes"
    assert ev("IF(A1+B1>10,A1*B1,A1-B1)", {"A1": 3.0, "B1": 9.0}) == 27.0


def test_if_is_lazy_for_errors():
    assert ev("IF(1>0, 1, 1/0)") == 1.0
    assert ev("IF(1<0, 1/0, 2)") == 2.0
    assert ev("IF(1>0, 1/0, 1)") is DIV0
    assert ev("IF(B1=0,0,A1/B1)", {"A1": 10.0, "B1": 0.0}) == 0.0


def test_if_does_not_look_up_cells_in_the_untaken_branch():
    seen = []

    def lookup(ref):
        seen.append(ref)
        return {"A1": 1.0, "B1": 10.0, "C1": 20.0}[ref]

    assert evaluate(parse_formula("IF(A1>0,B1,C1)"), lookup) == 10.0
    assert seen == ["A1", "B1"]


def test_if_with_two_arguments_returns_false_when_condition_fails():
    assert ev("IF(1>0,5)") == 5.0
    assert ev("IF(1<0,5)") is False


def test_if_condition_coercion():
    assert ev("IF(2,1,0)") == 1.0
    assert ev("IF(0,1,0)") == 0.0
    assert ev("IF(B4,1,0)") == 0.0
    assert ev('IF("yes",1,0)') is VALUE


def test_if_condition_error_propagates():
    assert ev("IF(C1>0,1,2)", {"C1": DIV0}) is DIV0


def test_if_blank_condition_comparison():
    assert ev('IF(D11>0,"pos","zero")') == "zero"


def test_nested_if_letter_grades():
    grade = 'IF(A1>=90,"A",IF(A1>=80,"B",IF(A1>=70,"C","F")))'
    assert ev(grade, {"A1": 95.0}) == "A"
    assert ev(grade, {"A1": 90.0}) == "A"
    assert ev(grade, {"A1": 85.0}) == "B"
    assert ev(grade, {"A1": 70.0}) == "C"
    assert ev(grade, {"A1": 50.0}) == "F"


def test_if_with_aggregate_condition():
    cells = {"A1": 10.0, "A2": 7.0}
    assert ev('IF(SUM(A1:A2)>15,"over","under")', cells) == "over"


def test_nested_function_calls():
    assert ev("SUM(MAX(A1:A3),MIN(A4,A5))", NUMS) == 15.0 + 16.0
    assert ev("MAX(A1,IF(A2>5,A3,A4))", NUMS) == 15.0


def test_if_argument_count_is_checked():
    assert ev("IF(1)") is NA
    assert ev("IF(1,2,3,4)") is NA


def test_aggregate_with_no_arguments_is_an_error():
    assert evaluate(Call("SUM", ()), lambda ref: None) is NA


def test_unknown_function_in_a_hand_built_tree_raises():
    with pytest.raises(ValueError, match="FOO"):
        evaluate(Call("FOO", (Number(1.0),)), lambda ref: None)


def test_cell_error_str_is_its_code():
    assert str(DIV0) == "#DIV/0!"
    assert str(CYCLE) == "#CYCLE"
    assert CellError("#DIV/0!") == DIV0


def test_lookup_receives_uppercase_cell_names():
    seen = []
    evaluate(Cell("B2"), lambda ref: seen.append(ref))
    assert seen == ["B2"]
