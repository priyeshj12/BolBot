"""Quick task: paste a product URL and start tasks from a preset, like surprise mode did."""

from collections.abc import Iterable

from textual.widget import Widget
from textual.widgets import Input, Label, Select

from bolbot.models import Preset, product_code_from_url
from bolbot.ui.dialogs import Dialog


class QuickTaskDialog(Dialog[tuple[str, Preset]]):
    heading = "quick task"
    confirm = "Start now"

    def __init__(self, presets: tuple[Preset, ...], suggestion: str) -> None:
        super().__init__()
        self._presets = presets
        self._suggestion = suggestion

    def fields(self) -> Iterable[Widget]:
        yield Label("Product URL (any URL with a code of 10 or more digits)")
        yield Input(self._suggestion, id="url")
        yield Label("Preset")
        yield Select(
            [(preset.name, preset) for preset in self._presets],
            value=self._presets[0],
            allow_blank=False,
            id="preset",
        )

    def answer(self) -> tuple[str, Preset]:
        url = self.query_one("#url", Input).value.strip()
        product_code_from_url(url)
        preset = self.query_one("#preset", Select).value
        assert isinstance(preset, Preset)
        return url, preset
