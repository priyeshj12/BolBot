"""The shared look of every dialog: a titled box that always says SIMULATION."""

from collections.abc import Iterable
from typing import ClassVar, TypeVar

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Label

from bolbot.errors import BolBotError

T = TypeVar("T")


class Dialog(ModalScreen[T | None]):
    """Asks for something. Returns the answer, or None when cancelled."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Cancel"),
    ]
    heading: ClassVar[str]
    confirm: ClassVar[str]
    dismiss_label: ClassVar[str] = "Cancel"

    def fields(self) -> Iterable[Widget]:
        raise NotImplementedError

    def answer(self) -> T:
        """Read the fields. Raise a BolBotError to show a problem and stay open."""
        raise NotImplementedError

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="dialog"):
            yield Label(f"SIMULATION: {self.heading}", classes="heading")
            yield from self.fields()
            yield Label("", id="problem")
            with Horizontal(id="buttons"):
                yield Button(self.confirm, variant="primary", id="confirm")
                yield Button(self.dismiss_label, id="cancel")

    @on(Button.Pressed, "#confirm")
    def submit(self) -> None:
        try:
            result = self.answer()
        except BolBotError as problem:
            self.query_one("#problem", Label).update(str(problem))
        else:
            self.dismiss(result)

    @on(Button.Pressed, "#cancel")
    def action_cancel(self) -> None:
        self.dismiss(None)
