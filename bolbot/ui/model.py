"""The state behind the dashboard, built only from events and never from the engine itself."""

from dataclasses import dataclass, field

from bolbot.events import (
    CaptchaChanged,
    Event,
    NotificationPrepared,
    ProductChanged,
    ProxyChanged,
    ReleaseScheduled,
    RunFinished,
    RunStarted,
    SessionOpened,
    StateChanged,
    TaskAdded,
)
from bolbot.models import TaskState
from bolbot.services.analytics import Analytics


@dataclass(slots=True)
class TaskRow:
    id: str
    group: str
    mode: str
    profile: str
    product: str
    proxy: str = ""
    state: TaskState = TaskState.IDLE
    stage: TaskState = TaskState.IDLE
    started_at: float = 0.0
    ended_at: float | None = None

    @property
    def is_active(self) -> bool:
        return self.state is not TaskState.IDLE and not self.state.is_final

    def elapsed(self, now: float) -> float:
        if self.state is TaskState.IDLE:
            return 0.0
        end = now if self.ended_at is None else self.ended_at
        return max(0.0, end - self.started_at)


@dataclass(slots=True)
class DashboardModel:
    scenario: str = ""
    seed: int = 0
    finished_at: float | None = None
    tasks: dict[str, TaskRow] = field(default_factory=dict)
    captchas: dict[str, CaptchaChanged] = field(default_factory=dict)
    proxies: dict[str, ProxyChanged] = field(default_factory=dict)
    products: dict[str, ProductChanged] = field(default_factory=dict)
    releases: list[ReleaseScheduled] = field(default_factory=list)
    notifications: list[NotificationPrepared] = field(default_factory=list)
    analytics: Analytics = field(default_factory=Analytics)

    def apply(self, event: Event) -> None:
        self.analytics(event)
        match event:
            case RunStarted():
                self.scenario, self.seed = event.scenario, event.seed
            case RunFinished():
                self.finished_at = event.at
            case TaskAdded():
                self.tasks[event.task_id] = TaskRow(
                    id=event.task_id,
                    group=event.group,
                    mode=event.mode,
                    profile=event.profile,
                    product=event.product,
                )
            case SessionOpened(task_id=task_id) if task_id in self.tasks:
                self.tasks[task_id].proxy = event.proxy
            case StateChanged():
                self._move(event)
            case CaptchaChanged():
                self.captchas[event.ticket] = event
            case ProxyChanged():
                self.proxies[event.proxy] = event
            case ProductChanged():
                self.products[event.code] = event
            case ReleaseScheduled():
                self.releases.append(event)
            case NotificationPrepared():
                self.notifications.append(event)

    def _move(self, event: StateChanged) -> None:
        row = self.tasks[event.task_id]
        if event.old is TaskState.IDLE:
            row.started_at, row.ended_at = event.at, None
        if event.new.is_final:
            row.ended_at = event.at
        row.state, row.stage = event.new, event.stage

    @property
    def groups(self) -> dict[str, list[TaskRow]]:
        groups: dict[str, list[TaskRow]] = {}
        for row in self.tasks.values():
            groups.setdefault(row.group, []).append(row)
        return groups

    def upcoming_releases(self, now: float) -> list[ReleaseScheduled]:
        return sorted(
            (release for release in self.releases if release.starts_at > now),
            key=lambda release: release.starts_at,
        )
