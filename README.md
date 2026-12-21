# BolBot

A multi-threaded checkout bot for bol.com that I built while I was in school, now rebuilt as a terminal simulation that never goes online.

> **Archived and non-functional.** BolBot no longer works and is not meant to. Everything you see here is a **simulation** with invented products, accounts and orders. This project is not affiliated with, endorsed by or connected to bol.com.

![The dashboard halfway through a simulated release](docs/dashboard.png)

<!--
Placeholder: swap the screenshot for a GIF if you like.
1. Make your terminal about 140 columns by 42 rows.
2. Start a screen recorder (ScreenToGif on Windows, Kap on macOS, Peek on Linux).
3. Run: python -m bolbot --demo --speed 2
4. Save the recording as docs/demo.gif and change the image line above to docs/demo.gif.
-->

Built from 2017, last updated in February 2025, rebuilt as this showcase in December 2026. The untouched original is under the git tag `v1-original`.

## What is this?

When a popular product goes on sale, it can be gone within seconds. A **checkout bot** is a program that does what a shopper does, only faster and many times at once: it logs in, waits until the product is in stock, puts it in the cart and goes to the payment page. Each of those parallel shoppers is called a **task**.

There was a huge craze around Pokemon cards at the time, and I was a huge fan who wanted those same products. So I built my own bot. It got me some nice pulls too, shoutout to Hidden Fates and the 25th anniversary Celebrations set.

<!-- TODO(author): add one or two sentences about what you learned from building it. -->

This version replaces the shop with a simulated one that only exists in memory. You can watch the whole process, and the code underneath, without anything leaving your computer.

## Try the demo

You need [Python](https://www.python.org/downloads/) 3.11 or later and [git](https://git-scm.com/downloads).

**Windows** (PowerShell or Command Prompt)

```
git clone https://github.com/priyeshj12/BolBot
cd BolBot
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m bolbot --demo
```

**macOS and Linux**

```sh
git clone https://github.com/priyeshj12/BolBot
cd BolBot
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bolbot --demo
```

The demo plays a release of 60 seconds and ends with the results. Press `q` to quit. The rest of this page writes `python` for the Python inside `.venv`.

No dashboard needed? `python -m bolbot --headless --speed max` plays the same release as plain text in well under a second.

## User guide

### Ways to start

| Command | What happens |
|---|---|
| `python -m bolbot` | Opens the dashboard with the tasks from `config/`. Nothing starts until you press a key. |
| `python -m bolbot --demo` | Plays a scripted release in the dashboard. |
| `python -m bolbot --headless` | Plays the same release as log lines. |

| Option | Meaning | Example |
|---|---|---|
| `--scenario NAME` | Which release to play: `hyped_release` (default), `quiet_restock` or `everything_goes_wrong` | `--scenario quiet_restock` |
| `--seed NUMBER` | The same seed and scenario always give the same run | `--seed 42` |
| `--speed NUMBER` | 2 is twice as fast. `max` never waits | `--speed max` |
| `--record FILE` | Save the run as JSON for the replay page | `--record run.json` |
| `--export FOLDER` | Save orders and generated accounts as CSV | `--export output` |
| `--config FOLDER` | Use another config folder | `--config my-config` |

### Screens

| Key | Screen | Shows |
|---|---|---|
| `1` | Dashboard | Task groups, every task with its status, running totals and the log |
| `2` | Monitor | Stock and price of watched products, and the release calendar with countdowns |
| `3` | Captchas | The queue of simulated challenges and how long each fake token stays valid |
| `4` | Proxies | Simulated latency and health, and which proxies are benched |
| `5` | Profiles | Shipping and bank details, and the quick task presets |
| `6` | Analytics | Success rate, checkout times, failures by stage and spend per product |
| `7` | Discord | The notifications the original would have sent, as a preview |

### Shortcuts

| Key | Action |
|---|---|
| Up and down | Choose a task group |
| `s` / `x` | Start / stop the chosen group |
| `d` | Duplicate the chosen group |
| `n` | Create a new group |
| `a` | Start the chosen group later, with a countdown |
| `t` | Quick task: paste a product URL, pick a preset and go |
| `c` | Confirm the simulated bank step of tasks that show HANDOFF |
| `p` | Test all proxies again |
| `v` | Show or hide simulated requests in the log |
| `e` | Export orders and accounts to CSV |
| `r` | Show the results, ready to save and share |
| `+` / `-` | Faster / slower |
| `q` | Quit |

### Modes

| Mode | Use |
|---|---|
| Safe | You know the product in advance. Tasks log in early and wait for stock. |
| Surprise | You only get the URL at release time. Paste it into a quick task. Follows the same route as safe mode, with more retries. |
| Generator | Creates simulated accounts instead of buying something. |

Every task moves through these states:

`IDLE > LOGIN > MONITOR > CART > CHECKOUT > PAYMENT > SUCCESS`

On the way it can pause in `CAPTCHA`, `RETRY` or `HANDOFF`, go back to `MONITOR` when the product sells out, or end in `FAILED` or `STOPPED`. The generator goes from `IDLE` through `REGISTER` to `SUCCESS`.

### Configuration

Everything works without changing anything. The files in `config/` are examples you can edit. Mistakes are reported with the file and field. Because this is a showcase, only `example.com` email addresses and [documentation IP addresses](https://www.rfc-editor.org/rfc/rfc5737) are accepted.

**`settings.json`**

| Field | Meaning | Example |
|---|---|---|
| `delay` | Milliseconds between two stock checks | `2000` |
| `atcDelay` | Milliseconds to wait before adding to the cart | `1500` |
| `retries` | Attempts per stage, for each mode | `{ "safe": 3, "surprise": 5, "generator": 3 }` |
| `maxRounds` | How often a task may go for the product, counting returns after a sell-out | `4` |
| `monitorTimeout` | Seconds a task waits for stock before it gives up | `600` |
| `handoffTimeout` | Seconds you have to confirm a manual step | `60` |
| `captchaWorkers` | Captchas that are handled at the same time | `3` |
| `proxyBenchAfter` | Failures in a row before a proxy is benched | `2` |
| `proxyBenchSeconds` | How long a benched proxy sits out | `30` |
| `exportDir` | Folder for exports from the dashboard | `"output"` |

**`tasks.csv`**, one task per line

| Column | Meaning | Example |
|---|---|---|
| `GROUP` | Tasks with the same name form a group | `Card collectors` |
| `EMAIL` | Fake account | `collector01@example.com` |
| `PASSWORD` | Fake password, masked everywhere | `Password123` |
| `PROFILE` | Name of a profile | `Home` |
| `URL` | Any URL that contains a product code of 10 or more digits | `https://shop.example.com/p/box/9900000000000001/` |
| `QUANTITY` | 1 to 10 | `1` |
| `MAX_PRICE` | Highest price per unit in euros, or empty for no limit | `59.99` |
| `AFTERPAY` | `YES` pays with AfterPay instead of iDEAL | `NO` |
| `HANDOFF` | `YES` pauses before paying until you press `c` | `NO` |

**`profiles.json`**, a list called `profiles`

| Field | Example |
|---|---|
| `name` | `"Home"` |
| `firstName`, `lastName` | `"Demo"`, `"Collector"` |
| `street`, `houseNumber` | `"Voorbeeldstraat"`, `"1"` |
| `postalCode`, `city` | `"1234 AB"`, `"Stad"` |
| `phone` | `"31600000001"` |
| `bank` (iDEAL bank code) | `"INGBNL2A"` |

**`presets.json`**, a list called `presets` for quick tasks

| Field | Meaning | Example |
|---|---|---|
| `name` | Shown in the quick task dialog | `"Careful buyer"` |
| `count` | Number of tasks | `2` |
| `profiles` | Profiles to divide over the tasks | `["Home", "School"]` |
| `quantity` | Units per task, 1 if left out | `1` |
| `maxPrice` | Highest price per unit in euros, no limit if left out | `60.0` |
| `afterpay`, `handoff` | `false` if left out | `true` |

**`gen.json`**, the template for generated accounts

| Field | Example |
|---|---|
| `first_name`, `last_name`, `password` | `"RandomName"`, `"RandomLastName"`, `"RandomPassword"` |
| `street`, `house_number`, `postal_code`, `city` | `"RandomStraat"`, `"1"`, `"1234 AB"`, `"Stad"` |
| `catchall` (every account gets a random name at this domain) | `"@example.com"` |
| `quantity` (number of accounts) | `5` |

**`proxylist.txt`** has one `host:port:user:pass` per line, for example `192.0.2.10:8080:demo:example`. Lines that start with `#` are skipped. An empty file means that tasks connect directly.

### Replay in the browser

`web/index.html` replays a recorded run. It is one static page that makes no external requests.

```sh
python -m http.server -d web
```

Then open <http://localhost:8000>. To record a new sample run:

```sh
python -m bolbot --headless --speed max --record web/sample_run.json
```

To host it on GitHub Pages, choose "Deploy from a branch" with the root folder under Settings, Pages. The replay is then at `/BolBot/web/`.

## How it worked

This is the route of the original code, from login to iDEAL. The steps come from reading the source, and several of them were broken in the last version. See [docs/BEFORE_AFTER.md](docs/BEFORE_AFTER.md).

```mermaid
flowchart TD
    A[Start one thread per task] --> B[Pick a random proxy and user agent]
    B --> C[Open the homepage for session cookies]
    C --> D[Read the CSRF and CRV tokens from the login page]
    D --> E[Post email and password]
    E -->|captcha| F[Ask an external service to solve it]
    F --> E
    E -->|logged in| G[Empty the basket]
    G --> H[Find the offer sold by bol.com itself]
    H -->|no offer yet| H
    H --> I[Add to cart]
    I --> J[Read the payment tokens from the checkout page]
    J --> K[Choose iDEAL and a bank]
    K --> L[Payment step 1: execute the payment plan]
    L --> M[Payment step 2: get the iDEAL page]
    M --> N[Send a Discord message and write a CSV line]
```

The historical URLs are kept unchanged in [`bolbot/endpoints.py`](bolbot/endpoints.py). The simulation only uses them as labels in its log.

## Architecture

```mermaid
flowchart LR
    subgraph Interfaces
        UI[Textual dashboard]
        CLI[Headless log]
        REC[JSON recording]
    end
    subgraph Engine
        SCH[Scheduler and virtual clock]
        RUN[Task runner and state machine]
        STG[Stages]
    end
    subgraph Services
        SRV[Monitor, captcha queue, proxy pool]
    end
    subgraph Simulation
        STO[SimulatedStore]
        SCN[Scenario and seed]
    end
    BUS((Event bus))
    UI -->|commands| SCH
    SCH --> RUN --> STG
    STG -->|Store interface| STO
    STG --> SRV
    SCN --> STO
    RUN --> BUS
    STG --> BUS
    SRV --> BUS
    STO --> BUS
    BUS --> UI
    BUS --> CLI
    BUS --> REC
    REC --> WEB[Replay page]
```

- **One state machine** for all modes, with a table of allowed moves.
- **One real thread per task**, like the original. A scheduler lets one thread run at a time, in simulated time, so a run can be repeated exactly.
- **The engine never prints.** It publishes events, and each interface decides what to show.
- **Stages return typed results or raise typed errors.** There is no `False` to forget about.

More detail, including the speed measurements, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Run the tests with `python -m pytest`.

## Original versus added

"Original" means that the feature was in the code under `v1-original`. In this version all of them are simulated.

| Feature | Origin | Note |
|---|---|---|
| Safe mode | Original | |
| Surprise mode | Original | Crashed in the last version, see the docs |
| Account generator | Original | |
| One thread per task | Original | The scheduler around it is new |
| Login with session warm-up and tokens | Original | |
| Captcha solving | Original | Used an external service. Now a fake token |
| Cart clearing | Original | |
| First-party offer selection | Original | Exact seller match is new |
| iDEAL bank selection and two-step payment | Original | |
| AfterPay | Original setting, new behaviour | The original read the setting but never used it |
| Retry with exponential backoff | Original | One shared policy is new |
| Proxy rotation | Original | Picked one random proxy per task |
| User agent rotation | Original | One agent per session is new |
| Delay settings | Original setting, new behaviour | The original printed them but never waited |
| Discord notification | Original | Was sent, is now only a preview |
| CSV export | Original | Masked passwords are new |
| Live dashboard | Added in the rebuild | The original printed lines to the console |
| Task groups | Added in the rebuild | |
| Quick task with presets | Added in the rebuild | Grew out of surprise mode |
| Product monitor with maximum price | Added in the rebuild | The original repeated its own offer check in every task |
| Reusable profiles | Added in the rebuild | The bank used to be a column in `tasks.csv` |
| Captcha queue with expiring tokens | Added in the rebuild | |
| Proxy tester, benching and rotation after a failure | Added in the rebuild | |
| Analytics | Added in the rebuild | |
| Release calendar and scheduled start | Added in the rebuild | |
| Manual handoff | Added in the rebuild | |
| Results screen | Added in the rebuild | |
| Simulated store, scenarios and seeds | Added in the rebuild | |
| Recording and browser replay | Added in the rebuild | |
| Automated tests | Added in the rebuild | |

The added features are inspired by the genre of all-in-one bots from that time. They are my own versions, not copies of a specific product.

## What I would do differently

The full list, with the original code next to the new design, is in [docs/BEFORE_AFTER.md](docs/BEFORE_AFTER.md). The main points:

1. **Make failure impossible to ignore.** The original returned `False` and callers did not check it, so a failed payment could be reported as successful. Typed errors fix that.
2. **Put a limit on every loop.** Some loops could never stop, and others could never repeat.
3. **Write code once.** Safe mode and surprise mode were near copies, so a fix in one never reached the other. That is how surprise mode ended up crashing.
4. **Keep secrets out of the console.** Tokens and proxy passwords were printed in full.
5. **Test without the real shop.** A simulated store would have caught almost every bug on the list.

## Disclaimer and license

This repository is a personal portfolio piece about software design. It cannot buy anything, log in anywhere or solve captchas, and it will not be updated to do so. bol.com, iDEAL, AfterPay, Discord and Pokemon are names of their respective owners, and are mentioned only to describe what the original project did.

**TODO(author): choose a license.** Either MIT, or "all rights reserved, for viewing only". Until then no license is granted.
