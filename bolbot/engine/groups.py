"""Task groups: which tasks belong together, and where each of them stands."""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from bolbot.config import MAX_TASKS_PER_GROUP
from bolbot.engine.machine import TaskMachine
from bolbot.engine.scheduler import Worker
from bolbot.errors import ConfigError
from bolbot.masking import Secret
from bolbot.models import Account, GroupSpec, Mode, Task


@dataclass(slots=True, eq=False)
class TaskEntry:
    """One task in a group, together with its state machine and its current thread."""

    task: Task
    machine: TaskMachine
    worker: Worker | None = None
    runs: int = 0

    @property
    def is_active(self) -> bool:
        return self.worker is not None and not self.machine.state.is_final


class GroupBook:
    """Creates tasks and keeps them in named groups."""

    def __init__(self) -> None:
        self._groups: dict[str, list[TaskEntry]] = {}
        self._created = 0

    def __contains__(self, name: str) -> bool:
        return name in self._groups

    def __getitem__(self, name: str) -> list[TaskEntry]:
        if name not in self._groups:
            raise ConfigError(f"unknown group: {name!r}")
        return self._groups[name]

    def entries(self) -> Iterator[TaskEntry]:
        for group in self._groups.values():
            yield from group

    def add(self, task: Task, machine: TaskMachine) -> TaskEntry:
        entry = TaskEntry(task, machine)
        self._groups.setdefault(task.group, []).append(entry)
        return entry

    def next_id(self) -> str:
        self._created += 1
        return f"T{self._created:02d}"

    def tasks_for(self, spec: GroupSpec) -> list[Task]:
        """Turn a group recipe into tasks with invented accounts."""
        if spec.name in self._groups:
            raise ConfigError(f"group already exists: {spec.name!r}")
        if not 1 <= spec.count <= MAX_TASKS_PER_GROUP:
            raise ConfigError(f"a group has 1 to {MAX_TASKS_PER_GROUP} tasks")
        tasks = []
        for index in range(spec.count):
            task_id = self.next_id()
            generates = spec.mode is Mode.GENERATOR
            email = "" if generates else f"collector{task_id[1:]}@example.com"
            tasks.append(
                Task(
                    id=task_id,
                    group=spec.name,
                    mode=spec.mode,
                    profile=(
                        "" if generates else spec.profiles[index % len(spec.profiles)]
                    ),
                    account=Account(email, Secret("example-password")),
                    product_url=spec.product_url,
                    options=spec.options,
                )
            )
        return tasks

    def copies_of(self, name: str) -> list[Task]:
        """Return the tasks of a group again, with new ids and a free group name."""
        entries = self[name]
        new_name = self.free_name(name)
        return [
            replace(entry.task, id=self.next_id(), group=new_name) for entry in entries
        ]

    def free_name(self, wanted: str) -> str:
        """Return the name itself, or the first numbered variant that is not taken."""
        name, number = wanted, 2
        while name in self._groups:
            name = f"{wanted} ({number})"
            number += 1
        return name
