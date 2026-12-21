"""The Textual app. It shows what the engine publishes and turns keys into commands."""

from collections import deque
from collections.abc import Callable
from threading import Thread
from typing import ClassVar, Final

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.widgets import Footer, Static, TabbedContent, TabPane

from bolbot.engine.engine import Engine
from bolbot.errors import BolBotError
from bolbot.events import Event, RunFinished
from bolbot.models import GroupSpec, Preset, format_clock
from bolbot.services.analytics import summary_lines
from bolbot.services.exporter import Exporter
from bolbot.ui.analytics import AnalyticsPane
from bolbot.ui.captcha import CaptchaPane
from bolbot.ui.dashboard import DashboardPane
from bolbot.ui.discord import DiscordPane
from bolbot.ui.groups import NewGroupDialog, ScheduleDialog
from bolbot.ui.model import DashboardModel
from bolbot.ui.monitor import MonitorPane
from bolbot.ui.profiles import ProfilesPane
from bolbot.ui.proxies import ProxyPane
from bolbot.ui.quick_task import QuickTaskDialog
from bolbot.ui.results import ResultsDialog
from bolbot.ui.widgets import Pane

REFRESH_SECONDS: Final = 1 / 12
SUGGESTED_URL: Final = "https://shop.example.com/p/mystery-drop/9900000000000099/"
SUMMARY_FILE: Final = "summary.txt"


class BolBotApp(App[None]):
    CSS_PATH = "bolbot.tcss"
    TITLE = "BolBot SIMULATION"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "start_group", "Start"),
        Binding("x", "stop_group", "Stop"),
        Binding("d", "duplicate_group", "Duplicate"),
        Binding("n", "new_group", "New"),
        Binding("a", "schedule_group", "Later"),
        Binding("t", "quick_task", "Quick task"),
        Binding("c", "confirm_handoffs", "Confirm"),
        Binding("p", "test_proxies", "Proxies"),
        Binding("v", "toggle_requests", "Requests"),
        Binding("e", "export", "Export"),
        Binding("r", "results", "Results"),
        Binding("plus,equals_sign", "change_speed(2)", "Faster", show=False),
        Binding("minus", "change_speed(0.5)", "Slower", show=False),
        Binding("q", "quit", "Quit"),
        *(
            Binding(str(number), f"show_tab({number})", show=False)
            for number in range(1, 8)
        ),
    ]

    def __init__(self, engine: Engine, *, scripted: bool) -> None:
        super().__init__()
        self._engine = engine
        self._scripted = scripted
        self._model = DashboardModel()
        self._exporter = Exporter()
        self._events: deque[Event] = deque()
        self._problems: deque[str] = deque()
        self.crash: BaseException | None = None
        self._thread = Thread(target=self._run_engine, name="engine", daemon=True)
        self._dashboard = DashboardPane()
        self._panes: tuple[Pane, ...] = (
            self._dashboard,
            MonitorPane(),
            CaptchaPane(),
            ProxyPane(),
            ProfilesPane(engine.config),
            AnalyticsPane(),
            DiscordPane(),
        )

    def compose(self) -> ComposeResult:
        yield Static(id="banner")
        with TabbedContent(id="tabs"):
            for number, pane in enumerate(self._panes, start=1):
                with TabPane(f"{number} {pane.label}", id=f"tab-{number}"):
                    yield pane
        yield Footer()

    # Engine thread.

    def _run_engine(self) -> None:
        try:
            if self._scripted:
                self._engine.run_scripted()
            else:
                self._engine.run_interactive()
        except Exception as problem:
            self.crash = problem

    def _command(self, action: Callable[[], None]) -> None:
        """Hand an action to the engine thread, and bring problems back as a message."""

        def guarded() -> None:
            try:
                action()
            except BolBotError as problem:
                self._problems.append(str(problem))

        if self._model.finished_at is None:
            self._engine.post(guarded)
        else:
            self.notify("This run is over. Start python -m bolbot to play freely.")

    # Life cycle and refreshing.

    def on_mount(self) -> None:
        self._engine.bus.subscribe(self._events.append)
        self._thread.start()
        self.set_interval(REFRESH_SECONDS, self._refresh)
        self.query_one("#groups").focus()

    def on_unmount(self) -> None:
        self._engine.shut_down()
        self._thread.join()

    @property
    def _now(self) -> float:
        finished = self._model.finished_at
        return self._engine.clock.estimate() if finished is None else finished

    def _refresh(self) -> None:
        if not self.is_running:  # one last tick can arrive while the app closes
            return
        if self.crash is not None:
            self.exit()
            return
        while self._problems:
            self.notify(self._problems.popleft(), severity="error")
        finished = False
        while self._events:
            event = self._events.popleft()
            self._model.apply(event)
            self._exporter(event)
            self._dashboard.log_event(event)
            finished = finished or isinstance(event, RunFinished)
        self._update_banner()
        self._active_pane.refresh_from(self._model, self._now)
        if finished:
            self.action_show_tab(6)
            self.action_results()

    def _update_banner(self) -> None:
        speed = self._engine.clock.speed
        pace = "max speed" if speed is None else f"speed x{speed:g}"
        self.query_one("#banner", Static).update(
            "SIMULATION, not affiliated with bol.com   "
            f"{format_clock(self._now)[:5]}   {pace}   "
            f"{self._model.scenario}, seed {self._model.seed}"
        )

    @property
    def _active_pane(self) -> Pane:
        active = self.query_one("#tabs", TabbedContent).active
        return self._panes[int(active.removeprefix("tab-")) - 1]

    # Keys.

    def action_show_tab(self, number: int) -> None:
        self.query_one("#tabs", TabbedContent).active = f"tab-{number}"

    def _for_selected_group(self, action: Callable[[str], None]) -> None:
        name = self._dashboard.selected_group
        if name is not None:
            self._command(lambda: action(name))

    def action_start_group(self) -> None:
        self._for_selected_group(self._engine.start_group)

    def action_stop_group(self) -> None:
        self._for_selected_group(self._engine.stop_group)

    def action_duplicate_group(self) -> None:
        self._for_selected_group(self._engine.duplicate_group)

    def action_new_group(self) -> None:
        def create(spec: GroupSpec | None) -> None:
            if spec is not None:
                self._command(lambda: self._engine.create_group(spec))

        profiles = self._engine.config.profiles
        self.push_screen(NewGroupDialog(profiles, SUGGESTED_URL), create)

    def action_schedule_group(self) -> None:
        def schedule(delay: int | None) -> None:
            if delay is not None:
                self._for_selected_group(
                    lambda name: self._engine.schedule_group(name, delay)
                )

        self.push_screen(ScheduleDialog(), schedule)

    def action_quick_task(self) -> None:
        def start(answer: tuple[str, Preset] | None) -> None:
            if answer is not None:
                self._command(lambda: self._engine.quick_task(*answer))

        presets = self._engine.config.presets
        self.push_screen(QuickTaskDialog(presets, SUGGESTED_URL), start)

    def action_confirm_handoffs(self) -> None:
        self._command(self._engine.confirm_handoffs)

    def action_test_proxies(self) -> None:
        self._command(self._engine.test_proxies)

    def action_toggle_requests(self) -> None:
        self._dashboard.verbose = not self._dashboard.verbose
        shown = "shown" if self._dashboard.verbose else "hidden"
        self.notify(f"Simulated requests are now {shown} in the log.")

    def action_change_speed(self, factor: float) -> None:
        def change() -> None:
            speed = self._engine.clock.speed
            if speed is not None:
                self._engine.clock.set_speed(min(64.0, max(0.25, speed * factor)))

        self._command(change)

    def action_export(self) -> None:
        folder = self._engine.config.settings.export_dir
        paths = self._exporter.write(folder)
        self.notify(f"Saved {' and '.join(path.name for path in paths)} in {folder}")

    def action_results(self) -> None:
        def save(text: str | None) -> None:
            if text is not None:
                folder = self._engine.config.settings.export_dir
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / SUMMARY_FILE
                path.write_text(text + "\n", encoding="utf-8")
                self.notify(f"Saved {path}")

        lines = summary_lines(
            self._model.analytics, self._model.scenario, self._model.seed
        )
        self.push_screen(ResultsDialog(lines), save)
