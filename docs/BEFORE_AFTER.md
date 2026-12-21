# Bugs in the old code

All of these are in the code under the tag `v1-original`. The ones with a * were also checked by running the old functions with a fake `requests`.

## Crashes

| Old code | Now |
| --- | --- |
| * `suprise()` reads `settings['2capkey']`, but that is not in `settings.json`, so surprise mode always crashed | Settings are checked when the bot starts |
| * `login()` calls `captcha()`, which does not exist. It should be `solve_captcha()` | One `CaptchaQueue` for login and registration |
| * There is a `time.sleep(1000)` right before that, and one in `send_discord_embed()` | Gone. Every wait goes through the clock and can be stopped |
| * `payment.py` calls `checkout.run_checkout()`, which does not exist | `SoldOut` sends a task back to the monitor |
| * `price` only gets a value in the fallback, so the normal way crashes | `open_checkout()` always returns the price |
| * `payment()` returns `False` when it fails, but the caller expects 3 values | Steps return a result or raise an error |
| * An empty `proxylist.txt` crashes every task, and it was empty by default | No proxies means no proxy |

## Loops and delays

| Old code | Now |
| --- | --- |
| The `while True` loops in `tasks.py` always stop after one time, so they never retry | A task goes back to the monitor, 4 times at most |
| The loop that looks for an offer never stops if there is none. The ATC loop only stops on status 200 or 403 | The monitor has a time out and every step has a maximum of attempts |
| * The comments in `tasks.py` say 2, 4, 8 seconds, but it waits 1, 2, 4. In `authentication.py` it was right | It waits 2, 4, 8 |
| `delay` and `atcDelay` are printed but not used | Both are used |

## Things that went wrong without an error

| Old code | Now |
| --- | --- |
| * If the last payment step fails it still prints "Payment successful", and then sleeps 1000 seconds in the Discord function | An order is only made after the last step |
| Nothing checks if ATC worked, so a task can go on to pay with an empty cart | A failed step stops the rest |
| Every seller with "Bol" in the name counts as bol.com | The name has to match completely |
| `AFTERPAY` is read but not used | AfterPay is a payment method |
| `OFFER_CACHE` is filled but never read | Gone |
| * `get_random_string()` picks a length once, so all emails are equally long | New length every time |
| `telephone` in `gen.json` is not used | Gone |
| Some requests use the random user agent and others a fixed one | One per task |

## Other

| Old code | Now |
| --- | --- |
| `main_login()` and `suprise()` are almost the same | One `BuyTask` for both |
| Headers and log lines are copied everywhere | Requests are in `shop.py`, log lines in `console.py` |
| Tokens and proxy passwords are printed | Never printed |
| Passwords of new accounts are saved in the CSV | Replaced by `********` |
| Threads write to the same CSV at the same time | Saved once, when all tasks are done |
| `os.system("clear")` does not work on Windows | Uses `cls` there |
| Config files are only found when you start from the project folder | Works from every folder |
| Unused `generate_crvtoken()` and double imports in `helpers.py` | Gone |

`webHook` and `capmonsterKey` are gone from the settings. Nothing gets sent or solved, so there is no reason to fill them in.
