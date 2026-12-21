"""Puts everything together: one object that runs a scenario or serves the dashboard."""

from collections.abc import Callable
from dataclasses import replace

from bolbot.config import Config
from bolbot.engine.clock import Clock
from bolbot.engine.groups import GroupBook, TaskEntry
from bolbot.engine.machine import TaskMachine
from bolbot.engine.runner import TaskRunner
from bolbot.engine.scheduler import Scheduler, Signal, Worker
from bolbot.errors import ConfigError
from bolbot.events import (
    EventBus,
    ReleaseScheduled,
    RunFinished,
    RunStarted,
    StateChanged,
    TaskAdded,
)
from bolbot.models import GroupSpec, Mode, Preset, Profile, Task, TaskState
from bolbot.services.captcha import CaptchaQueue
from bolbot.services.monitor import ProductMonitor
from bolbot.services.proxies import ProxyHealth, ProxyPool
from bolbot.services.user_agents import pick_user_agent
from bolbot.sim.catalog import Catalog
from bolbot.sim.rng import derive
from bolbot.sim.scenario import PriceChange, Restock, Scenario
from bolbot.sim.store import SimulatedStore
from bolbot.stages.base import TaskContext
from bolbot.store import Session

NO_PROFILE = Profile("", "", "", "", "", "", "", "", "")


class Engine:
    """All methods except `post` and `shut_down` belong to the engine thread.

    Interfaces on another thread wrap their calls: `engine.post(lambda: ...)`.
    """

    def __init__(
        self,
        config: Config,
        scenario: Scenario,
        *,
        seed: int | None = None,
        speed: float | None = 1.0,
    ) -> None:
        self.config = config
        self.scenario = scenario
        self.seed = scenario.seed if seed is None else seed
        self.bus = EventBus()
        self.clock = Clock(speed)
        self.scheduler = Scheduler(self.clock)
        self.catalog = Catalog(scenario.products, seed=self.seed)
        settings = config.settings
        self.proxies = ProxyPool(
            config.proxies,
            seed=self.seed,
            bus=self.bus,
            now=self._now,
            call_later=self.scheduler.call_later,
            bench_after=settings.proxy_bench_after,
            bench_seconds=settings.proxy_bench_seconds,
        )
        self.store = SimulatedStore(
            self.catalog, scenario.rates, self.bus, seed=self.seed, now=self._now
        )
        self.captchas = CaptchaQueue(
            self.scheduler,
            self.bus,
            slots=settings.captcha_workers,
            solve_seconds=scenario.rates.captcha_seconds,
            failure_rate=scenario.rates.captcha_failure,
        )
        self.monitor = ProductMonitor(
            self.scheduler,
            self.bus,
            self.store,
            delay=settings.monitor_delay,
            open_session=self._open_monitor_session,
        )
        self.groups = GroupBook()
        self._handoffs = Signal()
        self._handoffs_confirm_themselves = False
        self._planned_starts = 0
        self._active_tasks = 0
        self._finish_reason = ""

    def _now(self) -> float:
        return self.clock.now

    # Running.

    def run_scripted(self) -> None:
        """Play the scenario with its own task groups and return when it is over."""
        self._handoffs_confirm_themselves = True
        self._open_store()
        for planned in self.scenario.groups:
            self.create_group(planned.spec)
            self.schedule_group(planned.spec.name, planned.start_at)
        self.scheduler.call_later(
            self.scenario.duration, lambda: self._finish("time is up")
        )
        self.scheduler.run(finished=self._is_finished)
        self._report_finish()

    def run_interactive(self) -> None:
        """Offer the tasks from the config folder and wait for commands until shut down."""
        self._open_store()
        for task in self.config.tasks:
            self._add_task(replace(task, id=self.groups.next_id()))
        self.create_group(
            GroupSpec(
                name="Account generator",
                mode=Mode.GENERATOR,
                count=self.config.generator.quantity,
            )
        )
        self.scheduler.run(finished=lambda: bool(self._finish_reason), keep_alive=True)
        self._report_finish()

    def _report_finish(self) -> None:
        reason = self._finish_reason or "all tasks are done"
        self.bus.publish(RunFinished(at=self._now(), reason=reason))

    def _is_finished(self) -> bool:
        if self._finish_reason:
            return True
        return not self._planned_starts and not self._active_tasks

    def _finish(self, reason: str) -> None:
        self._finish_reason = reason

    def _open_store(self) -> None:
        self.bus.publish(
            RunStarted(
                at=self._now(),
                seed=self.seed,
                scenario=self.scenario.name,
                description=self.scenario.description,
            )
        )
        self.test_proxies()
        for restock in self.scenario.restocks:
            self._schedule_restock(restock)
        for change in self.scenario.price_changes:
            self._schedule_price_change(change)

    # Groups and tasks.

    def create_group(self, spec: GroupSpec) -> None:
        for task in self.groups.tasks_for(spec):
            self._add_task(task)

    def duplicate_group(self, name: str) -> None:
        for task in self.groups.copies_of(name):
            self._add_task(task)

    def quick_task(self, product_url: str, preset: Preset) -> None:
        """Create and start surprise tasks for a product URL right away."""
        name = self.groups.free_name(f"Quick: {preset.name}")
        self.create_group(preset.to_group(name, product_url))
        self.start_group(name)

    def start_group(self, name: str) -> None:
        for entry in self.groups[name]:
            self._start(entry)

    def stop_group(self, name: str) -> None:
        for entry in self.groups[name]:
            if entry.worker is not None:
                self.scheduler.cancel(entry.worker)

    def schedule_group(self, name: str, delay: float) -> None:
        """Start a group later. Anything but an immediate start enters the calendar."""
        if name not in self.groups:
            raise ConfigError(f"unknown group: {name!r}")
        if delay:
            self._announce(f"start of {name}", delay)
        self._planned_starts += 1
        self.scheduler.call_later(delay, lambda: self._start_planned(name))

    def _start_planned(self, name: str) -> None:
        self._planned_starts -= 1
        self.start_group(name)

    def confirm_handoffs(self) -> None:
        """Tell every task that waits for the user that the manual step is done."""
        self.scheduler.notify(self._handoffs)

    def _add_task(self, task: Task) -> None:
        product = ""
        if task.product_code:
            self._ensure_supply(task.product_code)
            product = self.catalog.shelf(task.product_code).name
        machine = TaskMachine(
            lambda old, new, reason: self._task_moved(task, machine, old, new, reason)
        )
        self.groups.add(task, machine)
        self.bus.publish(
            TaskAdded(
                at=self._now(),
                task_id=task.id,
                group=task.group,
                mode=task.mode,
                profile=task.profile,
                product=product,
            )
        )

    def _task_moved(
        self,
        task: Task,
        machine: TaskMachine,
        old: TaskState,
        new: TaskState,
        reason: str,
    ) -> None:
        if new.is_final:
            self._active_tasks -= 1
        self.bus.publish(
            StateChanged(
                at=self._now(),
                task_id=task.id,
                old=old,
                new=new,
                stage=machine.stage,
                reason=reason,
            )
        )

    def _start(self, entry: TaskEntry) -> None:
        if entry.is_active:
            return
        if entry.machine.state.is_final:
            entry.machine.move(TaskState.IDLE)
        entry.runs += 1
        self._active_tasks += 1
        entry.worker = self.scheduler.spawn(
            entry.task.id, lambda worker: self._run_task(entry, worker)
        )

    def _run_task(self, entry: TaskEntry, worker: Worker) -> None:
        task = entry.task
        rng = derive(self.seed, "task", task.id, entry.runs)
        ctx = TaskContext(
            task=task,
            profile=self.config.profiles.get(task.profile, NO_PROFILE),
            generator=self.config.generator,
            settings=self.config.settings,
            store=self.store,
            session=Session(
                task_id=task.id,
                rng=rng,
                proxy=self.proxies.assign(),
                user_agent=pick_user_agent(rng),
                sleep=lambda seconds: self.scheduler.sleep(worker, seconds),
            ),
            machine=entry.machine,
            scheduler=self.scheduler,
            worker=worker,
            bus=self.bus,
            captchas=self.captchas,
            monitor=self.monitor,
            wait_for_handoff=lambda: self._wait_for_handoff(worker),
        )
        TaskRunner(ctx, self.proxies).run()

    def _wait_for_handoff(self, worker: Worker) -> bool:
        if self._handoffs_confirm_themselves:
            self.scheduler.call_later(
                self.scenario.handoff_confirmed_after, self.confirm_handoffs
            )
        timeout = self.config.settings.handoff_timeout
        return self.scheduler.wait(worker, self._handoffs, timeout)

    def _open_monitor_session(self, worker: Worker, name: str) -> Session:
        rng = derive(self.seed, "monitor", name, self._now())
        return Session(
            task_id=name,
            rng=rng,
            proxy=self.proxies.direct,
            user_agent=pick_user_agent(rng),
            sleep=lambda seconds: self.scheduler.sleep(worker, seconds),
        )

    # The simulated outside world.

    def _announce(self, name: str, delay: float) -> None:
        now = self._now()
        self.bus.publish(
            ReleaseScheduled(at=now, name=name, starts_at=round(now + delay, 3))
        )

    def _schedule_restock(self, restock: Restock) -> None:
        shelf = self.catalog.shelf(restock.product_code)
        rng = derive(self.seed, "rivals", restock.product_code, restock.at)

        def deliver(times_left: int) -> None:
            shelf.deliver(restock.stock)
            for _ in range(restock.rivals):
                delay = rng.uniform(0, restock.rival_seconds)
                self.scheduler.call_later(delay, shelf.sell_to_rival)
            if times_left > 1:
                plan(restock.repeat_every, times_left - 1)

        def plan(delay: float, times_left: int) -> None:
            if restock.announced:
                self._announce(f"restock of {shelf.name}", delay)
            self.scheduler.call_later(delay, lambda: deliver(times_left))

        plan(restock.at, restock.times)

    def _schedule_price_change(self, change: PriceChange) -> None:
        shelf = self.catalog.shelf(change.product_code)

        def apply() -> None:
            shelf.price_cents = change.price_cents

        self.scheduler.call_later(change.at, apply)

    def _ensure_supply(self, product_code: str) -> None:
        """Give a product nobody has seen before a few surprise restocks of its own."""
        if product_code in self.catalog:
            return
        rng = derive(self.seed, "supply", product_code)
        self._schedule_restock(
            Restock(
                product_code=product_code,
                at=round(rng.uniform(4, 12), 1),
                stock=rng.randint(2, 6),
                rivals=rng.randint(0, 3),
                rival_seconds=6,
                announced=False,
                repeat_every=30,
                times=20,
            )
        )

    def test_proxies(self) -> None:
        """Measure every proxy with invented numbers and bench the ones that fail."""
        for proxy in self.proxies.members:
            self._test_proxy(proxy)

    def _test_proxy(self, proxy: ProxyHealth) -> None:
        rng = derive(self.seed, "proxy test", proxy.label, self._now())
        latency_ms = max(20, proxy.latency_ms + rng.randrange(-25, 26))
        passed = rng.random() >= self.scenario.rates.proxy_failure * proxy.unreliability
        self.scheduler.call_later(
            latency_ms / 1000,
            lambda: self.proxies.record_test(proxy, latency_ms, passed=passed),
        )

    # Safe to call from any thread.

    def post(self, action: Callable[[], None]) -> None:
        """Run an action on the engine thread as soon as possible."""
        self.scheduler.post(action)

    def shut_down(self) -> None:
        """End the run. Tasks that are still busy are stopped first."""
        self.post(lambda: self._finish("stopped by the user"))
