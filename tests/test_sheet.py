import pytest

from sheet import Sheet
from sheet.sheet import CircularReferenceError


def make(**cells):
    sheet = Sheet()
    for name, text in cells.items():
        sheet.set(name, text)
    sheet.recalculate()
    return sheet


def test_literals_display_as_typed():
    sheet = make(A1="5", A2="hello", A3="2.50", A4="-3")
    assert sheet.get_display("A1") == "5"
    assert sheet.get_display("A2") == "hello"
    assert sheet.get_display("A3") == "2.5"
    assert sheet.get_display("A4") == "-3"


def test_unset_cell_is_blank():
    assert make(A1="1").get_display("Z9") == ""


def test_formula_results_by_type():
    sheet = make(A1="=2+3", A2="=1/4", A3="=1>0", A4="=1/0", A5='="hi"', A6="=7/7")
    assert sheet.get_display("A1") == "5"
    assert sheet.get_display("A2") == "0.25"
    assert sheet.get_display("A3") == "TRUE"
    assert sheet.get_display("A4") == "#DIV/0!"
    assert sheet.get_display("A5") == "hi"
    assert sheet.get_display("A6") == "1"


def test_float_results_keep_full_precision():
    assert float(make(A1="=0.1+0.2").get_display("A1")) == pytest.approx(0.3)


def test_reference_to_blank_cell_displays_blank():
    sheet = make(A1="=B1", A2="=B1+1")
    assert sheet.get_display("A1") == ""
    assert sheet.get_display("A2") == "1"


def test_formulas_resolve_regardless_of_set_order():
    sheet = Sheet()
    sheet.set("C1", "=B1+1")
    sheet.set("B1", "=A1*2")
    sheet.set("A1", "4")
    sheet.recalculate()
    assert sheet.get_display("C1") == "9"


def test_recalculate_after_a_change_updates_dependents():
    sheet = make(A1="2", B1="=A1*10", C1="=B1+1")
    assert sheet.get_display("C1") == "21"
    sheet.set("A1", "3")
    sheet.recalculate()
    assert sheet.get_display("B1") == "30"
    assert sheet.get_display("C1") == "31"


def test_setting_empty_text_clears_the_cell():
    sheet = make(A1="5", B1="=A1+1")
    sheet.set("A1", "")
    sheet.recalculate()
    assert sheet.get_display("A1") == ""
    assert sheet.get_display("B1") == "1"


def test_ranges_and_functions():
    sheet = make(A1="1", A2="2", A3="x", B1="=SUM(A1:A3)", B2="=COUNT(A1:A3)")
    assert sheet.get_display("B1") == "3"
    assert sheet.get_display("B2") == "2"


def test_cell_names_are_case_insensitive():
    sheet = make(a1="5", b1="=a1+1")
    assert sheet.get_display("B1") == "6"
    assert sheet.get_display("a1") == "5"


def test_reference_to_invalid_cell_is_ref_error():
    sheet = make(A1="=A0", B1="=A0+1", C1="=SUM(A0:A2)", D1="=IF(1>0,A0,2)")
    assert sheet.get_display("A1") == "#REF!"
    assert sheet.get_display("B1") == "#REF!"
    assert sheet.get_display("C1") == "#REF!"
    assert sheet.get_display("D1") == "#REF!"


def test_if_does_not_touch_an_invalid_ref_in_the_untaken_branch():
    assert make(A1="=IF(1>0,5,A0)").get_display("A1") == "5"


@pytest.mark.parametrize("name", ["A0", "1A", "", "A", "A-1", "A1B"])
def test_invalid_cell_names_are_rejected(name):
    sheet = Sheet()
    with pytest.raises(ValueError, match="Invalid cell name"):
        sheet.set(name, "1")
    with pytest.raises(ValueError, match="Invalid cell name"):
        sheet.get_display(name)


@pytest.mark.parametrize("text", ["=", "=1+", "=(1", "=1 # 2", "=FOO(1)", "=1.2.3"])
def test_unparseable_formula_displays_error(text):
    assert make(A1=text).get_display("A1") == "#ERROR!"


def test_unparseable_formula_propagates_to_dependents():
    assert make(A1="=1+", B1="=A1+1").get_display("B1") == "#ERROR!"


@pytest.mark.parametrize("mode", ["incremental", "full"])
def test_self_reference_raises_circular_error(mode):
    sheet = Sheet(mode=mode)
    sheet.set("A1", "=A1")
    with pytest.raises(CircularReferenceError, match="involving: A1$"):
        sheet.recalculate()


@pytest.mark.parametrize("mode", ["incremental", "full"])
def test_loop_raises_circular_error_naming_its_cells(mode):
    sheet = Sheet(mode=mode)
    sheet.set("A1", "=B1")
    sheet.set("B1", "=C1")
    sheet.set("C1", "=A1+1")
    with pytest.raises(CircularReferenceError, match="involving: A1, B1, C1$"):
        sheet.recalculate()


@pytest.mark.parametrize("mode", ["incremental", "full"])
def test_dependent_of_a_loop_is_named_too(mode):
    sheet = Sheet(mode=mode)
    sheet.set("D1", "=A1+1")
    sheet.set("A1", "=B1")
    sheet.set("B1", "=A1")
    with pytest.raises(CircularReferenceError, match="involving: A1, B1, D1$"):
        sheet.recalculate()


@pytest.mark.parametrize("mode", ["incremental", "full"])
def test_edit_that_creates_a_loop_raises_and_keeps_old_values(mode):
    sheet = Sheet(mode=mode)
    sheet.set("A1", "1")
    sheet.set("B1", "=A1+1")
    sheet.recalculate()
    sheet.set("A1", "=B1")
    with pytest.raises(CircularReferenceError, match="involving: A1, B1$"):
        sheet.recalculate()
    assert sheet.get_display("A1") == "1"
    assert sheet.get_display("B1") == "2"


def test_long_cycle_message_is_truncated():
    sheet = Sheet()
    for i in range(1, 16):
        sheet.set(f"A{i}", f"=A{i % 15 + 1}")
    with pytest.raises(CircularReferenceError, match="and 5 more$"):
        sheet.recalculate()


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="Unknown mode"):
        Sheet(mode="bogus")


def test_failed_recalculate_keeps_previous_values():
    sheet = make(A1="1")
    sheet.set("B1", "=B1")
    with pytest.raises(CircularReferenceError):
        sheet.recalculate()
    assert sheet.get_display("A1") == "1"
    sheet.set("B1", "7")
    sheet.recalculate()
    assert sheet.get_display("B1") == "7"
