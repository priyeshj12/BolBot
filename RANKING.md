# 10x Win Hunt: ranking

Biggest win with the lowest risk first. All numbers come from the scripts in `bench/`: a local copy of the site with made up pages of 300 KB, not the real one.

## Ready

| Rank | Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1 | `10wh-read-pages-with-lxml` | High: 29 times less CPU from 10 tasks, 1.3 times faster orders with 1 task | Low | 33.4 s CPU, last order after 23.1 s, 205 MB (10 tasks) | 1.1 s, 2.7 s, 130 MB |
| 2 | `10wh-save-orders-right-away` | High: payment links are not late, and not lost when the bot is killed | Low | In the csv after 597 s (time out 600 s), 0 of 9 orders left after a kill | After 0.1 s, 9 of 9 left |
| 3 | `10wh-stop-right-away` | High on a slow or hanging site. Also: ctrl+c before the payment means no order | Low | 32.0 s and 30 more requests | 0.6 s and none |
| 4 | `10wh-log-does-not-block` | High when the terminal is paused, otherwise nothing. Also: no lines that run into each other | Low | First order after 32.1 s (paused for 30 s) | 3.0 s |
| 5 | `10wh-faster-startup` | Medium: every start, but the first real release starts 0.1 s later | Low | 143 ms until the menu | 30 ms |
| 6 | `10wh-group-menu` | Low: only noticeable from about 1,900 groups | Low | 2,983 ms with 10,000 groups | 3.7 ms |

`10wh-parse-one-page-at-a-time` is a smaller version of number 1 (32.1 to 6.8 s CPU) and not needed any more.

## Your choice

| Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- |
| `10wh-fresh-connection` | High when a connection died silently during a long wait, but slightly slower when it did not. How often that happens is unknown | Low | Dead: 14.25 s. Healthy: 2.17 s | Dead: 2.24 s. Healthy: 2.24 s |

## All together

`10wh-all-together` has numbers 1 to 6 in one branch, with the conflicts solved. 136 tests pass on Python 3.11 and 3.13. With 10 tasks: 0.9 s CPU instead of 30.6 s, the last order after 2.6 s instead of 21.0 s.

## Looked at, not worth it

- `sys.setswitchinterval`, turning off the garbage collector and other Python versions: the slowdown stays.
- Reading `tasks.csv` and `proxylist.txt`, stats and the export: a few ms, also with thousands of rows.
- Starting threads and sessions: under 0.1 ms per task. The 0.1 s between two tasks is on purpose, it spreads the requests.
- Memory leaks: none in 20 releases in a row.
- The network on a healthy line: 1.1 to 1.7 times at best. TLS and the certificates cost a few ms once.
- Printing the log, colours and the window title: about 0.2% of the CPU time with 5 tasks.
- The stock monitor: a restock is noticed after 1.3 to 1.7 s, most of that is the `delay` setting.
