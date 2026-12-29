# Measuring

These scripts run the real bot against a local copy of the site, with real sockets and real TLS. Every connection goes to 127.0.0.1, so nothing here can reach bol.com.

```
sh bench/make_certs.sh
pip install -r requirements.txt
python bench/run.py --tasks 10
python bench/run.py --tasks 10 --repo ../other-checkout
```

| Option | What it changes | Default |
| --- | --- | --- |
| `--tasks` | Number of tasks | 10 |
| `--page-kb` | Size of every page | 300 |
| `--rtt-ms` | Round trip time | 30 |
| `--server-ms` | Time the server thinks | 50 |
| `--mbit` | Bandwidth per connection, 0 is unlimited | 0 |
| `--drop` | Chance that a connection breaks halfway through an answer | 0 |
| `--basket` | Old items in the basket | 0 |

The page size, the times and the markup are made up. They are not measured on the real site.
