import re
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.coordinate import Coordinate
from textual.widgets import DataTable, Footer, Header, Input, Label, Static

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

_NAME = re.compile(r"([A-Z]+)([0-9]+)")


class Grid(DataTable):
    BINDINGS = [Binding("enter", "edit", "Edit")]

    def action_edit(self) -> None:
        self.app.begin_edit()


class SheetApp(App):
    CSS = """
    #formula-bar { height: 3; }
    #cell-name { width: 8; height: 3; content-align: center middle; text-style: bold; }
    #formula { width: 1fr; }
    #grid { height: 1fr; }
    #legend { height: 1; padding: 0 1; }
    #status { height: 1; padding: 0 1; background: $boost; }
    """
    BINDINGS = [
        Binding("escape", "cancel_edit", "Cancel"),
        Binding("ctrl+s", "save", "Save"),
        Binding("ctrl+q", "quit", "Quit"),
    ]
    FLASH_SECONDS = 1.0
    COLUMN_WIDTH = 11

    def __init__(self, path: str | Path, mode: str = "incremental") -> None:
        super().__init__()
        self.path = Path(path)
        self.sheet, data_rows, data_cols = load_csv(self.path, mode)
        self.rows = max(data_rows + 5, 20)
        self.cols = max(data_cols + 2, 8)
        self.selected = "A1"
        self.editing = False
        self.precedents: frozenset[str] = frozenset()
        self.dependents: frozenset[str] = frozenset()
        self.flashed: frozenset[str] = frozenset()
        self.status_text = ""
        self._flash_timer = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="formula-bar"):
            yield Label("A1", id="cell-name")
            yield Input(id="formula", disabled=True)
        yield Grid(id="grid", cursor_type="cell")
        yield Static(LEGEND, id="legend")
        yield Static("", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self.title = f"Sheet - {self.path.name}"
        grid = self.query_one(Grid)
        for c in range(self.cols):
            grid.add_column(col_name(c), key=col_name(c), width=self.COLUMN_WIDTH)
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

    def cell_text(self, name: str) -> Text:
        style = ""
        if name in self.flashed:
            style = FLASH_STYLE
        elif name in self.precedents:
            style = PRECEDENT_STYLE
        elif name in self.dependents:
            style = DEPENDENT_STYLE
        text = Text(self.sheet.get_display(name), style=style, no_wrap=True)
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

    def begin_edit(self) -> None:
        if self.editing:
            return
        self.editing = True
        box = self.query_one("#formula", Input)
        box.disabled = False
        box.value = self.sheet.get_text(self.selected)
        box.focus()
        box.cursor_position = len(box.value)
        self._set_status(f"Editing {self.selected}: Enter to save, Esc to cancel")

    def _end_edit(self) -> None:
        self.editing = False
        box = self.query_one("#formula", Input)
        box.value = self.sheet.get_text(self.selected)
        box.disabled = True
        self.query_one(Grid).focus()

    def action_cancel_edit(self) -> None:
        if self.editing:
            self._end_edit()
            self._set_status(f"Edit of {self.selected} cancelled")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if not self.editing:
            return
        name = self.selected
        self._end_edit()
        self.sheet.set(name, event.value)
        self.sheet.recalculate()
        recalculated = self.sheet.last_recalculated
        self._set_status(
            f"Recalculated {self.sheet.last_recalc_count} of "
            f"{len(self.sheet.cells())} cells"
        )
        self._select(name)
        self._flash(recalculated)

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
        self._set_status(f"Saved {len(self.sheet.cells())} cells to {self.path.name}")
