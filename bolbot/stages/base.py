"""The task context: everything a stage can see and use."""

from collections.abc import Callable
from dataclasses import dataclass

from bolbot.config import Settings
from bolbot.engine.machine import TaskMachine
from bolbot.engine.scheduler import Scheduler, Worker
from bolbot.errors import CaptchaFailed
from bolbot.events import EventBus, StepDone
from bolbot.models import GeneratorTemplate, Profile, Task, TaskState
from bolbot.services.captcha import CaptchaQueue, CaptchaToken
from bolbot.services.monitor import ProductMonitor
from bolbot.store import Session, Store


@dataclass(slots=True, kw_only=True)
class TaskContext:
    """Everything one task run needs. Stages get this and nothing else."""

    task: Task
    profile: Profile
    generator: GeneratorTemplate
    settings: Settings
    store: Store
    session: Session
    machine: TaskMachine
    scheduler: Scheduler
    worker: Worker
    bus: EventBus
    captchas: CaptchaQueue
    monitor: ProductMonitor
    wait_for_handoff: Callable[[], bool]
    captcha_token: CaptchaToken | None = None
    handoff_done: bool = False

    @property
    def now(self) -> float:
        return self.scheduler.clock.now

    def note(self, detail: str) -> None:
        self.bus.publish(StepDone(at=self.now, task_id=self.task.id, detail=detail))

    def usable_captcha(self) -> CaptchaToken | None:
        """Return the token left over from an earlier attempt, if it is still valid."""
        token = self.captcha_token
        return token if token is not None and token.expires_at > self.now else None

    def solve_captcha(self, site: str) -> CaptchaToken:
        """Pause the stage until the captcha queue delivers a fake token."""
        self.machine.move(TaskState.CAPTCHA, site)
        try:
            self.captcha_token = self.captchas.solve(
                self.worker, self.task.id, site, self.session.rng
            )
        except CaptchaFailed:
            self.machine.resume()
            raise
        self.machine.resume()
        return self.captcha_token

    def use_captcha(self) -> None:
        """Mark the current token as spent, because the store accepted it."""
        if self.captcha_token is not None:
            self.captchas.mark_used(self.captcha_token)
            self.captcha_token = None
