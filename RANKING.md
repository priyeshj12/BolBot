# 10x Win Hunt: ranking

Biggest win with the lowest risk first. All numbers come from the scripts in `bench/`: a local copy of the site with made up pages of 300 KB, not the real one.

## Ready

| Rank | Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1 | `10wh-save-orders-right-away` | High: payment links are not late, and not lost when the bot is killed | Low | In the csv after 597 s (time out 600 s), 0 of 9 orders left after a kill | After 0.1 s, 9 of 9 left |
| 2 | `10wh-stop-right-away` | High on a slow or hanging site. Also: ctrl+c before the payment means no order | Low | 32.0 s and 30 more requests | 0.6 s and none |
| 3 | `10wh-parse-one-page-at-a-time` (fallback, not needed if `10wh-read-pages-with-lxml` works out) | High from 10 tasks, none with 1 task. Slower on one busy core | Low | 32.1 s CPU, last order after 21.8 s (10 tasks) | 6.8 s CPU, 5.8 s |
| 4 | `10wh-faster-startup` | Medium: every start, but the first real release starts 0.1 s later | Low | 143 ms until the menu | 30 ms |
| 5 | `10wh-group-menu` | Low: only noticeable from about 1,900 groups | Low | 2,983 ms with 10,000 groups | 3.7 ms |

## Being built, numbers from prototypes

| Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- |
| `10wh-read-pages-with-lxml` | High | Medium, working on low | 30.0 s CPU, first order after 19.8 s (10 tasks) | 1.1 s CPU, 2.6 s |
| `10wh-log-does-not-block` | High when the terminal freezes. Also: no garbled lines | Medium, working on low | First order after 32.3 s (frozen for 30 s) | 3.0 s |
| `10wh-fresh-connection` | High when a connection died silently during the wait, otherwise nothing | Low | Order 14.3 s after the restock | 2.2 s |

## Looked at, not worth it

- `sys.setswitchinterval`, turning off the garbage collector and other Python versions: the slowdown stays.
- Reading `tasks.csv` and `proxylist.txt`, stats and the export: a few ms, also with thousands of rows.
- Starting threads and sessions: under 0.1 ms per task. The 0.1 s between two tasks is on purpose, it spreads the requests.
- Memory leaks: none in 20 releases in a row.
- The network on a healthy line: 1.1 to 1.7 times at best. TLS and the certificates cost a few ms once.
- Printing the log, colours and the window title: about 0.2% of the CPU time with 5 tasks.
- The stock monitor: a restock is noticed after 1.3 to 1.7 s, most of that is the `delay` setting.
