"""The success screen: a summary of the run that is easy to copy and share."""

from collections.abc import Iterable, Sequence
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.widget import Widget
from textual.widgets import Static

from bolbot.ui.dialogs import Dialog


class ResultsDialog(Dialog[str]):
    BINDINGS: ClassVar[list[BindingType]] = [Binding("q", "app.quit", "Quit")]
    heading = "results"
    confirm = "Save summary"
    dismiss_label = "Close"

    def __init__(self, lines: Sequence[str]) -> None:
        super().__init__()
        self._text = "\n".join(lines)

    def fields(self) -> Iterable[Widget]:
        yield Static(self._text, markup=False)

    def answer(self) -> str:
        return self._text
