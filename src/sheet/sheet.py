class Sheet:
    """A spreadsheet: raw cell text in, displayed values out."""

    def set(self, cell: str, text: str) -> None:
        """Store the raw text typed into a cell such as 'A1'; '' makes it blank."""
        raise NotImplementedError

    def recalculate(self) -> None:
        """Recalculate every cell changed since the last call, in dependency order."""
        raise NotImplementedError

    def get_display(self, cell: str) -> str:
        """Return the cell's rendered value as a string; valid after recalculate()."""
        raise NotImplementedError
