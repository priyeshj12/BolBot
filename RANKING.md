# 10x Win Hunt: ranking

Biggest win with the lowest risk first. All numbers come from the scripts in `bench/`: a local copy of the site with made up pages of 300 KB, not the real one.

## Ready

| Rank | Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1 | `10wh-faster-startup` | Medium: every start, but the first real release starts 0.1 s later | Low | 143 ms until the menu | 30 ms |
| 2 | `10wh-group-menu` | Low: only noticeable from about 1,900 groups | Low | 2,983 ms with 10,000 groups | 3.7 ms |

## Being built, numbers from prototypes

| Branch | Win | Risk | Before | After |
| --- | --- | --- | --- | --- |
| `10wh-read-pages-with-lxml` | High | Medium, working on low | 30.0 s CPU, first order after 19.8 s (10 tasks) | 1.1 s CPU, 2.6 s |
| `10wh-parse-one-page-at-a-time` | High, but less than the one above. Only one of the two is needed | Low | 30.0 s CPU, first order after 19.8 s (10 tasks) | 5.9 s CPU, 4.1 s |
| `10wh-save-orders-right-away` | High: payment links are not lost or late | Medium, working on low | In the csv when the last task ends, up to the time out | Right after the order |

## Looked at, not worth it

- `sys.setswitchinterval`, turning off the garbage collector and other Python versions: the slowdown stays.
- Reading `tasks.csv` and `proxylist.txt`, stats and the export: a few ms, also with thousands of rows.
- Starting threads and sessions: under 0.1 ms per task. The 0.1 s between two tasks is on purpose, it spreads the requests.
- Memory leaks: none in 20 releases in a row.
