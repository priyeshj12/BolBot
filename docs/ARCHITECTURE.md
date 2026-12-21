# Architecture

## Where to start reading

1. `bolbot/engine/runner.py` is the story of one task.
2. `bolbot/stages/` holds the steps, one file per state.
3. `bolbot/engine/scheduler.py` is the most technical part: threads that always run in the same order.
4. `bolbot/engine/engine.py` connects all parts.

| Folder or file | Responsibility |
|---|---|
| `endpoints.py` | Historical URLs, unchanged, used as labels only |
| `config.py` | Loads and validates the `config/` folder |
| `models.py`, `errors.py`, `masking.py` | Shared data types, typed errors, secrets that mask themselves |
| `events.py`, `recording.py` | Event types, the event bus and the JSON recording |
| `store.py` | The `Store` interface and the data it returns |
| `engine/` | Clock, scheduler, state machine, retry policy, task runner and groups |
| `stages/` | Login, monitor, cart, checkout, payment, register |
| `services/` | Product monitor, captcha queue, proxy pool, user agents, notifier, exporter, analytics |
| `sim/` | Simulated store, catalog, scenarios and seeded randomness |
| `ui/` | Dashboard screens and the headless log |

## State machine

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> LOGIN
    IDLE --> REGISTER
    LOGIN --> MONITOR
    MONITOR --> CART
    CART --> CHECKOUT
    CART --> MONITOR: sold out
    CHECKOUT --> PAYMENT
    CHECKOUT --> MONITOR: sold out
    PAYMENT --> SUCCESS
    REGISTER --> SUCCESS
    LOGIN --> CAPTCHA
    REGISTER --> CAPTCHA
    PAYMENT --> HANDOFF
    HANDOFF --> PAYMENT
    CAPTCHA --> LOGIN
    CAPTCHA --> REGISTER
    SUCCESS --> [*]
```

Left out of the drawing to keep it readable: `RETRY` interrupts every stage except `MONITOR`, and every state can end in `FAILED` or `STOPPED`, except `IDLE`, which can only be stopped. A finished task can go back to `IDLE` to run again.

`CAPTCHA`, `RETRY` and `HANDOFF` are interruptions. They must return to the exact stage they interrupted, and `TaskMachine` refuses anything else.

`REGISTER` and `HANDOFF` were added to the state list of the rebuild plan. The account generator does not log in, and a task that waits for a person is not the same as a task that retries.

## Threads that can be repeated

A checkout bot spends nearly all its time waiting. Python threads are fine for that, but threads that race each other give a different result every time, which rules out replays and makes tests unreliable.

So every task has its own thread, and there is one baton:

- A thread only runs while it holds the baton.
- When it waits, it writes down the simulated time at which it wants to continue and passes the baton on.
- The scheduler hands the baton to whoever is due first. Ties go to whoever made the appointment first.

This gives three things:

- **The same seed gives the same log**, down to the last character.
- **No locks around shared data**, because only one thread touches it at a time.
- **Any speed.** At `--speed max` the clock jumps straight to the next appointment. The threads then pass the baton directly to each other, which took about a third less time than going through the main loop when measured with 1,000 tasks.

The dashboard has its own thread and reads events from a queue, so drawing never slows a task down.

### Measurements

A full scenario of 60 simulated seconds, at maximum speed, in a Linux container with 4 cores and Python 3.13:

| Tasks | Events | Time |
|---|---|---|
| 100 | 2,444 | 0.11 s |
| 500 | 10,358 | 0.51 s |
| 1,000 | 20,121 | 0.91 s |

A single loop without threads would be faster still, because switching threads is what costs the most. I kept the threads because one thread per task is what the original was about.

## Randomness

`sim/rng.py` derives a separate generator for every task, proxy and product from the seed and a name. Adding a task therefore does not change the luck of the others, although they do compete for the same stock.

## Offline by design

- `Store` has one implementation, `SimulatedStore`, and it only changes variables in memory.
- No module imports a network library. `tests/test_offline.py` checks every import.
- The same file plays every scenario while all socket connections are blocked.
- The Discord message is built and shown, but there is no code to send it.

Every simulated request appears in the log as `simulated GET <url>`, with the historical address the original would have used. Press `v` in the dashboard to see them.

## Masking

Passwords, tokens and proxy credentials are stored as `Secret`, which always prints as `****`. There is no method to read the value back, because nothing real is ever sent. Recordings and CSV exports go through the same type.
