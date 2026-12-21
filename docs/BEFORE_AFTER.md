# Before and after

Every problem below was confirmed in the original source (tag `v1-original`). Those marked "ran" were also triggered by running the original functions with the network replaced by stubs.

## Crashes

| Problem in the original | Confirmed | Design in the rebuild |
|---|---|---|
| `suprise()` reads `settings['2capkey']`, which is not in `settings.json`, so surprise mode stops with a `KeyError` (`tasks.py:135`) | ran | Settings are loaded once into a typed object. Missing and unknown fields are reported at startup |
| `login()` calls `captcha(...)`, which does not exist. The real function is `solve_captcha` (`modules/authentication.py:137`) | ran, `NameError` | One captcha queue, used by login and registration. Strict type checks catch unknown names |
| A leftover `time.sleep(1000)` right before that call, and another in `send_discord_embed` (`helpers.py:162`) | ran | All waiting goes through the scheduler, has a limit and can be cancelled |
| `payment.py` calls `checkout.run_checkout`, which does not exist (`modules/payment.py:32`) | ran, `AttributeError` | `SoldOut` is a typed error. The runner sends the task back to `MONITOR` |
| `price` is only assigned in the script fallback of `scraping_payment_tokens`, so the normal path crashes (`modules/payment.py:63`) | ran, `UnboundLocalError` | The store returns a complete `PaymentPlan` or raises an error |
| `payment()` returns `False` on failure while callers unpack three values (`tasks.py:51`) | ran, `TypeError` | Stages return typed results or raise typed errors |
| An empty `proxylist.txt`, which is what shipped, crashes every task (`utils/proxymanager.py:14`) | ran, `ValueError` | An empty list means a direct connection |

## Loops and timing

| Problem in the original | Confirmed | Design in the rebuild |
|---|---|---|
| The `while True` loops in `tasks.py` set `payment_var = True` just before testing it, so they can never retry | read | One loop over a limited number of rounds, used by every mode |
| The offer loop in `checkout.py` never ends while there is no first-party offer. The add-to-cart loop ends on status 200 or 403, but repeats forever on anything else | read | The product monitor has a timeout, and every stage has a maximum number of attempts |
| The backoff comments in `tasks.py` say 2, 4, 8 seconds, but `2 ** attempt` counts from 0 and gives 1, 2, 4. The same comment in `authentication.py` is correct, because that loop counts from 1 | ran | `RetryPolicy.delay_after()` gives 2, 4, 8, and a test checks it |
| `delay` and `atcDelay` are printed at startup but never used | read | `delay` is the time between stock checks, `atcDelay` the pause before adding to the cart |

## Silent mistakes

| Problem in the original | Confirmed | Design in the rebuild |
|---|---|---|
| When the last payment step fails, `payment()` still prints "Payment successful" and passes `False` on as the payment link, which then triggers the 1000 second sleep (`modules/payment.py:244`) | ran | An order only exists after the last step succeeded |
| The result of `add_to_cart` is ignored, so a task goes on to pay with an empty cart (`tasks.py:48`) | read | A failed stage raises, so the next stage never starts |
| Any seller with "Bol" in the name counts as bol.com itself (`modules/checkout.py:40`) | read | The name must match completely. The simulated store includes "Bolder Deals" to prove it |
| `AFTERPAY` is read from `tasks.csv` and passed along, but nothing uses it | read | AfterPay is a payment method and skips the bank choice |
| `OFFER_CACHE` is written but never read | read | Removed. Tasks that want the same product share one monitor |
| `get_random_string` picks its random length once, at import, so all accounts in a run get names of the same length (`helpers.py:19`) | ran | The length is chosen on every call |
| `telephone` in `gen.json` is never used | read | Removed. A fake number is generated |
| The random user agent is only used for some requests. Others send a hardcoded one in the same session | read | A session has one user agent for its whole life |

## Structure and safety

| Problem in the original | Confirmed | Design in the rebuild |
|---|---|---|
| `main_login` and `suprise` are near duplicates | read | Safe and surprise mode are the same route with different settings |
| The same headers and log formatting are copied through every module | read | The store publishes requests in one place, and events format themselves |
| CSRF, CRV and XSRF tokens and complete proxy credentials are printed to the console | read | Secrets mask themselves in logs, exports and recordings |
| Generated passwords are written to CSV in plain text | read | Masked |
| Several threads append to the same CSV files without a lock | read | Results are collected from events and written once |
| `os.system("clear")` fails on Windows | read | Textual draws the screen on every platform |
| Paths such as `config/settings.json` only work from the project folder | read | Paths are based on the location of the package |
| `helpers.py` imports `settings` without using it, `generate_crvtoken` is never called and `requests`, `time` and `Fore` are imported twice | read | Removed |

## Settings that disappeared

`webHook` and `capmonsterKey` are gone on purpose. The simulation sends no messages and solves no captchas, so it should not ask for a webhook or a key. The config loader refuses both fields.
