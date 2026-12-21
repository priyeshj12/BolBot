"""Dialogs for task groups: create one, or start one at a later moment."""

from collections.abc import Iterable

from textual.widget import Widget
from textual.widgets import Checkbox, Input, Label, Select

from bolbot.config import MAX_TASKS_PER_GROUP, parse_price, parse_quantity
from bolbot.errors import ConfigError
from bolbot.models import GroupSpec, Mode, TaskOptions, product_code_from_url
from bolbot.ui.dialogs import Dialog

MAX_DELAY = 3600


class NewGroupDialog(Dialog[GroupSpec]):
    heading = "new task group"
    confirm = "Create"

    def __init__(self, profiles: Iterable[str], suggestion: str) -> None:
        super().__init__()
        self._profiles = list(profiles)
        self._suggestion = suggestion

    def fields(self) -> Iterable[Widget]:
        yield Label("Name")
        yield Input("My group", id="name")
        yield Label("Mode")
        yield Select(
            [(mode.value, mode) for mode in Mode],
            value=Mode.SAFE,
            allow_blank=False,
            id="mode",
        )
        yield Label("Product URL (not used by the generator)")
        yield Input(self._suggestion, id="url")
        yield Label("Profile")
        yield Select(
            [(name, name) for name in self._profiles],
            value=self._profiles[0],
            allow_blank=False,
            id="profile",
        )
        yield Label(f"Number of tasks (1 to {MAX_TASKS_PER_GROUP})")
        yield Input("3", id="count")
        yield Label("Quantity per task (1 to 10)")
        yield Input("1", id="quantity")
        yield Label("Maximum price in euros (empty for none)")
        yield Input("", id="max-price")
        yield Checkbox("Pay with AfterPay instead of iDEAL", id="afterpay")
        yield Checkbox("Manual handoff before paying", id="handoff")

    def _text(self, name: str) -> str:
        return self.query_one(f"#{name}", Input).value.strip()

    def answer(self) -> GroupSpec:
        mode = self.query_one("#mode", Select).value
        assert isinstance(mode, Mode)
        name = self._text("name")
        if not name:
            raise ConfigError("the group needs a name")
        generates = mode is Mode.GENERATOR
        if not generates:
            product_code_from_url(self._text("url"))
        limit = self._text("max-price")
        return GroupSpec(
            name=name,
            mode=mode,
            count=parse_quantity(self._text("count"), MAX_TASKS_PER_GROUP),
            profiles=(str(self.query_one("#profile", Select).value),),
            product_url="" if generates else self._text("url"),
            options=TaskOptions(
                quantity=parse_quantity(self._text("quantity")),
                max_price_cents=parse_price(limit) if limit else None,
                afterpay=self.query_one("#afterpay", Checkbox).value,
                handoff=self.query_one("#handoff", Checkbox).value,
            ),
        )


class ScheduleDialog(Dialog[int]):
    heading = "start this group later"
    confirm = "Schedule"

    def fields(self) -> Iterable[Widget]:
        yield Label(f"Start in how many seconds (1 to {MAX_DELAY})")
        yield Input("15", id="delay")

    def answer(self) -> int:
        return parse_quantity(self.query_one("#delay", Input).value.strip(), MAX_DELAY)
