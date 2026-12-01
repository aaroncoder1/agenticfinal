import re
from pathlib import Path

from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.coordinate import Coordinate
from textual.message import Message
from textual.widgets import DataTable, Input, Label, Static

from .files import cell_name, col_index, col_name, load_csv, save_csv

PRECEDENT_STYLE = "on #1b4f8a"
DEPENDENT_STYLE = "on #8a5a12"
FLASH_STYLE = "black on #e6d84a"
ERROR_STYLE = "bold red"

LEGEND = (
    "[on #1b4f8a]  [/] depends on   "
    "[on #8a5a12]  [/] used by   "
    "[black on #e6d84a]  [/] just recalculated   "
    "[bold red]#ERR[/] error"
)

HINTS = "type to edit  [b]Enter[/b] edit  [b]Del[/b] clear  [b]^Z[/b] undo  [b]^S[/b] save  [b]^Q[/b]/[b]F10[/b] quit"

_NAME = re.compile(r"([A-Z]+)([0-9]+)")
_NUMBER = re.compile(r"-?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


def pretty(display: str) -> str:
    """Round long decimals for the grid; the formula bar still shows exact text."""
    if not _NUMBER.fullmatch(display):
        return display
    value = float(display)
    if value.is_integer():
        return display
    short = f"{value:.4f}".rstrip("0").rstrip(".")
    return short if short not in ("0", "-0") else display


class FormulaInput(Input):
    """The editor: Enter commits downward, Tab commits rightward."""

    BINDINGS = [
        Binding("enter", "commit(1, 0)", show=False),
        Binding("tab", "commit(0, 1)", show=False),
        Binding("shift+tab", "commit(0, -1)", show=False),
    ]

    class Committed(Message):
        def __init__(self, value: str, down: int, right: int) -> None:
            super().__init__()
            self.value = value
            self.down = down
            self.right = right

    def action_commit(self, down: int, right: int) -> None:
        self.post_message(self.Committed(self.value, down, right))

    def on_focus(self) -> None:
        self.app.begin_edit()

    def on_blur(self) -> None:
        self.app.abandon_edit()


class Grid(DataTable):
    BINDINGS = [
        Binding("enter", "edit", "Edit", show=False),
        Binding("f2", "edit", "Edit", show=False),
        Binding("delete", "clear", "Clear", show=False),
        Binding("backspace", "clear", "Clear", show=False),
    ]

    def action_edit(self) -> None:
        self.app.begin_edit()

    def action_clear(self) -> None:
        self.app.clear_selected()

    def on_key(self, event: events.Key) -> None:
        if event.is_printable and event.character:
            event.stop()
            event.prevent_default()
            self.app.begin_edit(replace_with=event.character)


class SheetApp(App):
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    SheetApp { background: #0f111a; color: #c8cde0; }

    #titlebar { height: 1; padding: 0 2; background: #161925; }
    #title { width: 1fr; color: #7aa2f7; text-style: bold; }
    #hints { width: auto; color: #6c7086; }

    #formula-bar { height: 3; padding: 0 1; }
    #cell-name {
        width: 9; height: 3; border: round #3b4261;
        content-align: center middle; color: #7aa2f7; text-style: bold;
    }
    #fx { width: 5; height: 3; content-align: center middle; color: #565f89; text-style: italic; }
    #formula {
        width: 1fr; height: 3; border: round #3b4261;
        background: #0f111a; color: #e6e9f5; padding: 0 1;
    }
    #formula:focus { border: round #7aa2f7; background: #0f111a; }
    #formula-bar.editing #cell-name { border: round #e0af68; color: #e0af68; }
    #formula-bar.editing #formula { border: round #e0af68; }

    #grid {
        height: 1fr; background: #0f111a; scrollbar-size-vertical: 1;
        scrollbar-size-horizontal: 1; scrollbar-background: #0f111a;
        scrollbar-color: #2a2f45; scrollbar-color-hover: #3b4261;
        scrollbar-corner-color: #0f111a;
    }
    #grid > .datatable--header { background: #161925; color: #7f849c; text-style: bold; }
    #grid > .datatable--header-cursor { background: #232842; color: #7aa2f7; }
    #grid > .datatable--header-hover { background: #1c2030; color: #7f849c; }
    #grid > .datatable--fixed { background: #161925; color: #565f89; }
    #grid > .datatable--fixed-cursor { background: #232842; color: #7aa2f7; }
    #grid > .datatable--cursor { background: #3d59a1; color: #ffffff; text-style: bold; }
    #grid > .datatable--hover { background: #1c2030; }

    #legend { height: 1; padding: 0 2; background: #161925; color: #7f849c; }
    #status { height: 1; padding: 0 2; background: #0f111a; color: #9aa5ce; }
    """
    BINDINGS = [
        Binding("escape", "cancel_edit", "Cancel", show=False),
        Binding("ctrl+z", "undo", "Undo", show=False),
        Binding("ctrl+y", "redo", "Redo", show=False),
        Binding("ctrl+s", "save", "Save", show=False),
        Binding("ctrl+q", "request_quit", "Quit", show=False),
        Binding("f10", "request_quit", "Quit", show=False),
    ]
    FLASH_SECONDS = 1.0
    MIN_COLUMN_WIDTH = 8
    MAX_COLUMN_WIDTH = 22

    def __init__(self, path: str | Path, mode: str = "incremental") -> None:
        super().__init__()
        self.path = Path(path)
        self.sheet, data_rows, data_cols = load_csv(self.path, mode)
        self.rows = max(data_rows + 5, 20)
        self.cols = max(data_cols + 2, 8)
        self.selected = "A1"
        self.editing = False
        self.dirty = False
        self._quit_armed = False
        self._undo: list[tuple[str, str, str]] = []
        self._redo: list[tuple[str, str, str]] = []
        self.precedents: frozenset[str] = frozenset()
        self.dependents: frozenset[str] = frozenset()
        self.flashed: frozenset[str] = frozenset()
        self.status_text = ""
        self._flash_timer = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="titlebar"):
            yield Static("", id="title")
            yield Static(HINTS, id="hints")
        with Horizontal(id="formula-bar"):
            yield Label("A1", id="cell-name")
            yield Label("fx", id="fx")
            yield FormulaInput(id="formula", select_on_focus=False)
        yield Grid(id="grid", cursor_type="cell")
        yield Static(LEGEND, id="legend")
        yield Static("", id="status")

    def on_mount(self) -> None:
        self.title = f"Sheet - {self.path.name}"
        self._update_title()
        grid = self.query_one(Grid)
        for c in range(self.cols):
            grid.add_column(col_name(c), key=col_name(c), width=self._column_width(c))
        for r in range(self.rows):
            grid.add_row(
                *(self.cell_text(cell_name(r, c)) for c in range(self.cols)),
                key=str(r + 1),
                label=str(r + 1),
            )
        grid.focus()
        self._select("A1")
        self._set_status(
            f"Loaded {self.path.name}: {len(self.sheet.cells())} cells "
            f"({self.rows} rows x {self.cols} columns shown)"
        )

    def _column_width(self, col: int) -> int:
        widest = max(
            (len(pretty(self.sheet.get_display(cell_name(r, col)))) for r in range(self.rows)),
            default=0,
        )
        return max(self.MIN_COLUMN_WIDTH, min(widest + 2, self.MAX_COLUMN_WIDTH))

    def _update_title(self) -> None:
        mark = "  [#e0af68]●[/] unsaved" if self.dirty else ""
        self.query_one("#title", Static).update(f"▍Sheet  [dim]{self.path.name}[/]{mark}")

    def cell_text(self, name: str) -> Text:
        style = ""
        if name in self.flashed:
            style = FLASH_STYLE
        elif name in self.precedents:
            style = PRECEDENT_STYLE
        elif name in self.dependents:
            style = DEPENDENT_STYLE
        display = self.sheet.get_display(name)
        shown = pretty(display)
        justify = "right" if _NUMBER.fullmatch(display) else "left"
        text = Text(shown, style=style, no_wrap=True, overflow="ellipsis", justify=justify)
        if self.sheet.is_error(name):
            text.stylize(ERROR_STYLE)
        return text

    def _coord(self, name: str) -> Coordinate | None:
        match = _NAME.fullmatch(name)
        if not match:
            return None
        row, col = int(match.group(2)) - 1, col_index(match.group(1))
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return Coordinate(row, col)
        return None

    def _refresh_cells(self, names) -> None:
        grid = self.query_one(Grid)
        for name in names:
            coord = self._coord(name)
            if coord is not None:
                grid.update_cell_at(coord, self.cell_text(name))

    def _set_status(self, message: str) -> None:
        self.status_text = message
        self.query_one("#status", Static).update(message)

    def _select(self, name: str) -> None:
        if self.editing:
            self._end_edit()
        previous = self.precedents | self.dependents
        self.selected = name
        self.precedents = self.sheet.dependencies_of(name)
        self.dependents = self.sheet.dependents_of(name)
        self.query_one("#cell-name", Label).update(name)
        self.query_one("#formula", Input).value = self.sheet.get_text(name)
        self._refresh_cells(previous | self.precedents | self.dependents)

    def on_data_table_cell_highlighted(self, event: DataTable.CellHighlighted) -> None:
        coord = event.coordinate
        self._select(cell_name(coord.row, coord.column))

    def begin_edit(self, replace_with: str | None = None) -> None:
        if self.editing:
            return
        self.editing = True
        self._quit_armed = False
        self.query_one("#formula-bar").add_class("editing")
        box = self.query_one("#formula", Input)
        box.value = self.sheet.get_text(self.selected) if replace_with is None else replace_with
        box.focus()
        box.cursor_position = len(box.value)
        self._set_status(
            f"Editing {self.selected}: Enter to save, Tab to save and go right, Esc to cancel"
        )

    def _end_edit(self) -> None:
        self.editing = False
        self.query_one("#formula-bar").remove_class("editing")
        self.query_one("#formula", Input).value = self.sheet.get_text(self.selected)
        self.query_one(Grid).focus()

    def abandon_edit(self) -> None:
        if self.editing:
            self._end_edit()
            self._set_status(f"Edit of {self.selected} cancelled")

    def action_cancel_edit(self) -> None:
        self.abandon_edit()

    def on_formula_input_committed(self, event: FormulaInput.Committed) -> None:
        if not self.editing:
            return
        name = self.selected
        self._end_edit()
        self._apply(name, event.value)
        self._move(event.down, event.right)

    def clear_selected(self) -> None:
        if not self.editing:
            self._apply(self.selected, "")

    def _apply(self, name: str, text: str, record: bool = True) -> None:
        old = self.sheet.get_text(name)
        if text != old:
            self.dirty = True
            self._update_title()
            if record:
                self._undo.append((name, old, text))
                self._redo.clear()
        self.sheet.set(name, text)
        self.sheet.recalculate()
        recalculated = self.sheet.last_recalculated
        message = (
            f"Recalculated {self.sheet.last_recalc_count} of "
            f"{len(self.sheet.cells())} cells"
        )
        if self.sheet.is_error(name):
            message += f"  |  {name} shows {self.sheet.get_display(name)}"
        self._set_status(message)
        self._select(name)
        self._flash(recalculated)

    def action_undo(self) -> None:
        self._replay(self._undo, self._redo, "undo", "Undid", restore_old=True)

    def action_redo(self) -> None:
        self._replay(self._redo, self._undo, "redo", "Redid", restore_old=False)

    def _replay(self, source, sink, action: str, verb: str, restore_old: bool) -> None:
        if self.editing:
            return
        if not source:
            self._set_status(f"Nothing to {action}")
            return
        entry = source.pop()
        sink.append(entry)
        name, old, new = entry
        self._apply(name, old if restore_old else new, record=False)
        coord = self._coord(name)
        if coord is not None:
            self.query_one(Grid).move_cursor(row=coord.row, column=coord.column)
        self._set_status(f"{verb} {name}  |  {self.status_text}")

    def _move(self, down: int, right: int) -> None:
        grid = self.query_one(Grid)
        row = min(max(grid.cursor_row + down, 0), self.rows - 1)
        col = min(max(grid.cursor_column + right, 0), self.cols - 1)
        grid.move_cursor(row=row, column=col)

    def _flash(self, names: frozenset[str]) -> None:
        if self._flash_timer is not None:
            self._flash_timer.stop()
        previous = self.flashed
        self.flashed = frozenset(names)
        self._refresh_cells(previous | self.flashed)
        self._flash_timer = self.set_timer(self.FLASH_SECONDS, self._end_flash)

    def _end_flash(self) -> None:
        previous = self.flashed
        self.flashed = frozenset()
        self._flash_timer = None
        self._refresh_cells(previous)

    def action_save(self) -> None:
        save_csv(self.sheet, self.path)
        self.dirty = False
        self._quit_armed = False
        self._update_title()
        self._set_status(f"Saved {len(self.sheet.cells())} cells to {self.path.name}")

    def action_request_quit(self) -> None:
        if self.dirty and not self._quit_armed:
            self._quit_armed = True
            self._set_status("Unsaved changes: Ctrl+S to save, or Ctrl+Q again to quit anyway")
            return
        self.exit()
