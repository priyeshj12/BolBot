# BolBot

A multi-threaded checkout bot for bol.com. Archived, and turned into a simulation.

**This bot does not work anymore and it is not supposed to.** Everything it does is a SIMULATION: the shop, accounts, proxies, captchas, orders and payments are all fake, and nothing goes online. This project has nothing to do with bol.com.

```
---------------------------------
1. Start safe tasks with created accounts
2. Start surprise tasks with created accounts
3. Start account generator
4. Test proxies
5. Show stats
6. Show last Discord webhook
7. Exit
[14:02:11] Please select: 1
---------------------------------
[10:00:20.222] [SIM] [Monitor] - 9900000000000001 IN STOCK: 5 for EUR 49.99
[10:00:22.283] [SIM] [Task 8] - Trying to add to cart
[10:00:22.483] [SIM] [Task 8] - Added 1 item(s) to cart
[10:00:22.788] [SIM] [Task 8] - Executing payment (1/2)
[10:00:23.069] [SIM] [Task 8] - Executing payment (2/2)
[10:00:23.249] [SIM] [Task 8] - Checkout complete: order SIM-690779, EUR 49.99, 3.03 sec
```

<!-- Want a GIF here? Record your terminal while running "python main.py --demo --speed 3",
     save it as docs/demo.gif and put ![Demo](docs/demo.gif) above this line. -->

The first draft is from April 2021 and the last version is from February 2025. The code of that version is still here under the tag `v1-original`. In December 2026 I cleaned it up and replaced the shop with a simulated one.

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
python main.py
```

This is for Command Prompt. In PowerShell the fourth line is `venv\Scripts\Activate.ps1`.

### Mac and Linux

```
git clone https://github.com/priyeshj12/BolBot
cd BolBot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Just want to see it run?

```
python main.py --demo
```

This runs all tasks once and takes about a minute. Add `--speed max` to see the result right away.

## Modes

| Option | What it does |
| --- | --- |
| 1. Safe | For when you know the product. Tasks log in early and wait for stock. |
| 2. Surprise | For when the URL drops at release time. Paste it and the tasks start. |
| 3. Account generator | Makes simulated accounts with random emails. |
| 4. Test proxies | Shows the ping of every proxy and which ones are dead. |
| 5. Show stats | Checkouts, success rate, checkout times, where tasks failed and what you spent. |
| 6. Show last Discord webhook | The message the old bot sent after a checkout. It is only shown. |

Mode 1 and 2 ask which group of tasks to start. Ctrl+c stops the tasks and brings you back to the menu. Checkouts and accounts are saved in the `output` folder.

## Options

| Option | What it does |
| --- | --- |
| `--demo` | Run all safe tasks once, without the menu |
| `--scenario quiet_restock` | Pick a release: `hyped_release` (default), `quiet_restock` or `everything_goes_wrong` |
| `--speed 3` | 3 times as fast, or `max` for no waiting at all |
| `--seed 5` | The same seed always gives the same result |

## Config

Emails have to end with `@example.com` and proxies have to be in the documentation IP ranges, so you can not fill in a real account or proxy.

### settings.json

| Field | What it is | Example |
| --- | --- | --- |
| `delay` | Time between two stock checks in ms | `2000` |
| `atcDelay` | Time to wait before adding to cart in ms | `1500` |
| `timeOut` | How long a task waits for stock in seconds | `600` |
| `captchaSlots` | How many captchas can be solved at once | `3` |
| `debug` | Show every request the old bot would have sent | `false` |

### tasks.csv

| Column | What it is | Example |
| --- | --- | --- |
| `GROUP` | Name of the group | `Trainer box` |
| `EMAIL` | Account email | `collector01@example.com` |
| `PASSWORD` | Account password | `Password123` |
| `PROFILE` | Name from profiles.csv | `Home` |
| `URL` | Product URL with a code of 10 or more numbers | `https://shop.example.com/p/box/9900000000000001/` |
| `QUANTITY` | 1 to 10 | `1` |
| `MAX_PRICE` | Highest price per item, or empty | `59.99` |
| `AFTERPAY` | YES for AfterPay, NO for iDEAL | `NO` |

### profiles.csv

| Column | Example |
| --- | --- |
| `NAME` | `Home` |
| `FIRST_NAME`, `LAST_NAME` | `Demo`, `Collector` |
| `STREET`, `HOUSE_NUMBER` | `Voorbeeldstraat`, `1` |
| `POSTAL_CODE`, `CITY` | `1234 AB`, `Stad` |
| `BANK` (iDEAL bank code) | `INGBNL2A` |

### gen.json

| Field | Example |
| --- | --- |
| `first_name`, `last_name`, `password` | `RandomName`, `RandomLastName`, `RandomPassword` |
| `street`, `house_number`, `postal_code`, `city` | `RandomStraat`, `1`, `1234 AB`, `Stad` |
| `catchall` | `@example.com` |
| `quantity` (how many accounts) | `5` |

### proxylist.txt

One `host:port:user:pass` per line, for example `192.0.2.10:8080:demo:example`. Leave it empty to run without proxies.

## How the old bot worked

1. Start a thread for every task, with a random proxy and user agent
2. Open the homepage to get cookies
3. Scrape the CSRF and CRV token from the login page and log in
4. If there is a captcha, send it to a solving service
5. Clear the cart
6. Look for the offer of bol.com itself, not of another seller
7. Add it to cart
8. Scrape the payment tokens from the checkout page
9. Set iDEAL with your bank
10. Execute the payment in 2 steps and get the iDEAL link
11. Send it to Discord and save it to a CSV file

The URLs are still in `bolbot/endpoints.py`, but only as text for the log. Set `debug` to `true` to see them.

## Files

| File | What it does |
| --- | --- |
| `menu.py` | The menu and command line options |
| `release.py` | Puts everything together and starts the threads |
| `tasks.py` | The steps of a checkout task and a generator task |
| `shop.py` | The simulated shop |
| `monitor.py` | Checks stock for all tasks at once |
| `clock.py` | Simulated time for the threads |
| `captcha.py`, `proxies.py` | Fake captcha tokens, and proxies that can fail |
| `config.py` | Reads and checks the config files |
| `stats.py`, `export.py`, `discord.py` | Results |
| `scenarios/` | Stock, prices and bad luck of every simulated release |

Run the tests with `python -m pytest`.

## Old and new

| Feature | Old bot | Now |
| --- | --- | --- |
| Menu with safe mode, surprise mode and generator | Yes | Same menu, 4 options added |
| One thread per task | Yes | Yes |
| Login, captcha, clear cart, ATC, iDEAL | Yes | Simulated |
| Only buys from bol.com itself | Yes | Simulated |
| Retries with backoff | Yes | Yes, in one place |
| Random proxy and user agent | Yes | Simulated |
| Discord webhook | Yes | Made but never sent |
| CSV export | Yes | Yes, without passwords |
| AfterPay | Only a column, did nothing | Simulated |
| `delay` and `atcDelay` | Only printed, did nothing | Used |
| Task groups | No | New |
| Profiles | No | New |
| Stock monitor and max price | No, every task checked for itself | New |
| Captcha slots and tokens that expire | No | New |
| Proxy tester and benching bad proxies | No | New |
| Stats | No | New |
| Scenarios, seeds and speed | No | New |
| Tests | No | New |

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

This project is only here to show how it was made. It can not buy anything, log in anywhere or solve captchas. All names belong to their owners.
