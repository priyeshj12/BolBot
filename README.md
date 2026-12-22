# BolBot

A multi-threaded checkout bot for bol.com, made in Python with requests.

**Archived and only here to show the code.** It was made for the site as it was in February 2025, it is not maintained and I do not expect it to work anymore. This project has nothing to do with bol.com.

```
---------------------------------
1. Start safe tasks with created accounts
2. Start surprise tasks with created accounts
3. Start account generator
4. Test proxies
5. Show stats
6. Exit
```

This is what a checkout looks like in the demo:

```
[SIM] [10:00:20.088] [Monitor] - 9900000000000001 IN STOCK
[SIM] [10:00:20.797] [Task 5] - Found offer of bol.com between 4 sellers
[SIM] [10:00:22.297] [Task 5] - Trying to add to cart
[SIM] [10:00:22.597] [Task 5] - Added 1 item(s) to cart
[SIM] [10:00:22.597] [Task 5] - Opening checkout
[SIM] [10:00:23.209] [Task 5] - iDEAL bank set to RABONL2U
[SIM] [10:00:23.209] [Task 5] - Executing payment (1/2)
[SIM] [10:00:23.524] [Task 5] - Executing payment (2/2)
[SIM] [10:00:23.790] [Task 5] - Checkout complete: order SIM-232945, EUR 49.99, 3.70 sec
```

<!-- Want a GIF here? Record your terminal while running "python -m demo --auto --speed 3",
     save it as docs/demo.gif and put ![Demo](docs/demo.gif) above this line. -->

The first draft is from April 2021 and the last version is from February 2025. The code of that version is still here under the tag `v1-original`. In December 2026 I cleaned up the code.

## What is this?

Popular products sell out in seconds. A checkout bot does the same as a normal customer, but faster and many times at once: log in, wait for stock, add to cart, pay. One of those customers is called a task.

There was a huge craze on Pokemon cards when I was in school. I was a huge fan and needed those same items, so I made this. Got some nice pulls from it too, shoutout Hidden Fates and the 25th anniversary set.

I learned a lot about requests, how antibot works and how to make Python faster. Later on I would rather have made it in Go or Rust.

## Installation

You need Python 3.11 or later.

### Windows

```
git clone https://github.com/priyeshj12/BolBot
cd BolBot
py -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
python -m demo
```

This is for Command Prompt. In PowerShell the fourth line is `venv\Scripts\Activate.ps1`.

### Mac and Linux

```
git clone https://github.com/priyeshj12/BolBot
cd BolBot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m demo
```

## Demo

The demo runs the real bot against a fake shop in memory, so you can see it work without going online. Every line starts with `[SIM]`.

```
python -m demo
```

You get the same menu as the bot. With `python -m demo --auto` all tasks start right away.

| Option | What it does |
| --- | --- |
| `--auto` | Start all tasks without the menu |
| `--scenario quiet_restock` | Pick a release: `hyped_release` (default), `quiet_restock` or `everything_goes_wrong` |
| `--speed 3` | 3 times as fast, or `max` for no waiting at all |
| `--seed 5` | The same seed always gives the same result |

## The bot

```
python main.py
```

It does not start with the example account in `config/tasks.csv`, so nothing gets sent by accident.

| Option | What it does |
| --- | --- |
| 1. Safe | For when you know the product. Tasks log in early and wait for stock. |
| 2. Surprise | For when the URL drops at release time. Paste it and the tasks start. |
| 3. Account generator | Left out, see [What I left out](#what-i-left-out). |
| 4. Test proxies | Shows which proxies work and how fast they are. |
| 5. Show stats | Checkouts, success rate, checkout times, where tasks failed and what you spent. |

Mode 1 and 2 ask which group of tasks to start. Ctrl+c stops the tasks and brings you back to the menu. Checkouts are saved in `successful_checkouts.csv`. With iDEAL you still have to pay with the link yourself.


## What I left out

The old bot could also solve captchas, make accounts and use random user agents. I left those out of the new version on purpose. The captcha part never worked at login because of a bug, but it could if I cleaned it up and put it in here. I see that as a security risk and I do not want to publish something that gets past the protection of a site.

You can still see how I did it in the [old](old) folder. That is my code from February 2025 as it was, bugs included. The bot does not use it and I will not fix it. If the site asks for a captcha, the task just stops.

## Config

### settings.json

| Field | What it is | Example |
| --- | --- | --- |
| `webHook` | Discord webhook for checkouts, or empty | `""` |
| `delay` | Time between two stock checks in ms | `2000` |
| `atcDelay` | Time to wait before adding to cart in ms | `1500` |
| `timeOut` | How long to wait for stock in seconds | `600` |

### tasks.csv

| Column | What it is | Example |
| --- | --- | --- |
| `GROUP` | Name of the group | `Main` |
| `EMAIL` | Account email | `test_mail@example.com` |
| `PASSWORD` | Account password | `Password123` |
| `URL` | Product URL with a code of 10 or more numbers | `https://shop.example.com/p/box/9900000000000001/` |
| `BANK` | iDEAL bank code | `INGBNL2A` |
| `QUANTITY` | 1 to 10 | `1` |
| `AFTERPAY` | YES if your account pays with AfterPay, NO for iDEAL | `NO` |
| `MAX_PRICE` | Highest price, or empty | `59.99` |

### proxylist.txt

One `host:port:user:pass` per line, for example `192.0.2.10:8080:demo:example`. Leave it empty to run without proxies.

## How it works

1. Start a thread for every task, each with its own session and proxy
2. Open the homepage to get cookies
3. Scrape the CSRF and CRV token from the login page and log in
4. Wait until the monitor sees stock
5. Clear the cart
6. Look for the offer of bol.com itself, not of another seller, and add it to cart
7. Scrape the payment tokens from the checkout page and check the price
8. Set iDEAL with your bank
9. Execute the payment in 2 steps and get the iDEAL link. With AfterPay it is 1 step, without a bank or a link
10. Save it to a CSV file and send it to Discord

| File | What it does |
| --- | --- |
| `menu.py` | The menu |
| `release.py` | Starts the threads and holds what the tasks share |
| `tasks.py` | The steps of one task, with retries |
| `shop.py` | All requests to the site |
| `endpoints.py` | The URLs |
| `monitor.py` | Checks stock for all tasks at once |
| `proxies.py` | Divides the proxies and benches bad ones |
| `clock.py` | Threads and waiting |
| `config.py` | Reads and checks the config files |
| `stats.py`, `export.py`, `discord.py` | Results |

If the payment tokens are not on the checkout page, the page is saved in `response_dump.html` so you can see what changed.

## Tests

```
python -m pytest
```

The tests never go online. The requests get answers from made up pages, and full runs use the fake shop from `demo/`.

## Old and new

| Feature | Old bot | Now |
| --- | --- | --- |
| Menu with safe and surprise mode | Yes | Yes |
| One thread per task | Yes | Yes |
| Login, clear cart, ATC, iDEAL | Yes | Yes |
| Only buys from bol.com itself | Yes | Yes |
| Retries with backoff | Yes | Yes, in one place |
| Proxies | Random one per task | Divided over the tasks, bad ones get benched |
| Discord webhook and CSV export | Yes | Yes |
| `delay` and `atcDelay` | Only printed, did nothing | Used |
| AfterPay | Set in your account, but the code still chose iDEAL | Skips the iDEAL part |
| Captcha solving, account generator, random user agent | Yes | In the `old` folder, not used |
| Task groups | No | New |
| Stock monitor and max price | No | New |
| Proxy tester | No | New |
| Stats | No | New |
| Demo and tests | No | New |

The new features are inspired by the all-in-one bots of that time.

## What I would do differently

- Stop when something fails. The old bot could say "Payment successful" when it was not.
- Put a limit on every loop.
- Not copy safe mode to make surprise mode. Surprise mode crashed because one copy was not updated.
- Not print tokens and proxy passwords.
- Test against a fake shop from the start.

All the bugs I found in the old code are in [docs/BEFORE_AFTER.md](docs/BEFORE_AFTER.md).

## License

MIT, see [LICENSE](LICENSE).

This project is for educational purposes and to show my code. Do not use it on a site that does not allow it. All names belong to their owners.
