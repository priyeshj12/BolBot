"""Tab 5: the reusable profiles and quick task presets from the config folder."""

from collections import Counter

from textual.app import ComposeResult
from textual.widgets import Static

from bolbot.config import Config
from bolbot.models import Preset, format_price
from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import LiveTable, Pane


class ProfilesPane(Pane):
    label = "Profiles"

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config

    def compose(self) -> ComposeResult:
        yield Static("Profiles (config/profiles.json)", classes="heading")
        yield LiveTable(
            "Profile", "Name", "Address", "Phone", "iDEAL bank", "Tasks", id="profiles"
        )
        yield Static("Quick task presets (config/presets.json)", classes="heading")
        yield LiveTable(
            "Preset",
            "Tasks",
            "Profiles",
            "Quantity",
            "Max price",
            "Extras",
            id="presets",
        )

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        users = Counter(row.profile for row in model.tasks.values())
        self.query_one("#profiles", LiveTable).show(
            {
                name: (
                    name,
                    f"{profile.first_name} {profile.last_name}",
                    f"{profile.street} {profile.house_number}, "
                    f"{profile.postal_code} {profile.city}",
                    profile.phone,
                    profile.bank,
                    str(users[name]),
                )
                for name, profile in self._config.profiles.items()
            }
        )
        self.query_one("#presets", LiveTable).show(
            {preset.name: _preset_cells(preset) for preset in self._config.presets}
        )


def _preset_cells(preset: Preset) -> tuple[str, ...]:
    options = preset.options
    extras = [
        label
        for label, enabled in (
            ("AfterPay", options.afterpay),
            ("manual handoff", options.handoff),
        )
        if enabled
    ]
    limit = options.max_price_cents
    return (
        preset.name,
        str(preset.count),
        ", ".join(preset.profiles),
        str(options.quantity),
        "none" if limit is None else format_price(limit),
        ", ".join(extras) or "none",
    )
