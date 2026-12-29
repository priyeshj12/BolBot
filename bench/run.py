"""Measures one full release of the real bot against the local site in site.py.

Every connection the bot opens is sent to 127.0.0.1, whatever the host name is, so this can
not reach the real site. The code to measure comes from --repo, so any checkout can be compared.
Prints one line of JSON.
"""
import argparse
import json
import os
import resource
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def redirect_everything(port):
    """All names resolve to the local site. The default CA bundle gets our CA added, so the
    bot loads and checks certificates exactly like it normally does."""
    for name in list(os.environ):
        if name.lower() in ("http_proxy", "https_proxy", "all_proxy", "requests_ca_bundle", "curl_ca_bundle"):
            del os.environ[name]
    os.environ["NO_PROXY"] = "*"

    def getaddrinfo(host, wanted, *args, **kwargs):
        if wanted not in (443, "443", "https"):
            raise OSError(f"bench: refused {host}:{wanted}")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    socket.getaddrinfo = getaddrinfo
    import certifi

    bundle = Path(tempfile.mkdtemp()) / "cacert.pem"
    shutil.copy(certifi.where(), bundle)
    with bundle.open("a") as file:
        file.write("\n" + (HERE / "certs" / "ca.pem").read_text())
    certifi.where = lambda: str(bundle)


def start_site(args):
    port = free_port()
    command = [sys.executable, str(HERE / "site.py"), "--port", str(port)]
    for name in ("rtt_ms", "server_ms", "page_kb", "basket", "drop", "mbit"):
        command += ["--" + name.replace("_", "-"), str(getattr(args, name))]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "ready"
    return port, process


def parse():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(HERE.parent))
    parser.add_argument("--tasks", type=int, default=10)
    parser.add_argument("--delay", type=int, default=2000, help="settings.json: delay")
    parser.add_argument("--atc-delay", type=int, default=1500, help="settings.json: atcDelay")
    parser.add_argument("--settle", type=float, default=1.0, help="seconds between everyone waiting and the restock")
    parser.add_argument("--limit", type=float, default=300, help="give up after this many seconds")
    parser.add_argument("--rtt-ms", type=float, default=30)
    parser.add_argument("--server-ms", type=float, default=50)
    parser.add_argument("--page-kb", type=int, default=300)
    parser.add_argument("--basket", type=int, default=0)
    parser.add_argument("--drop", type=float, default=0)
    parser.add_argument("--mbit", type=float, default=0)
    parser.add_argument("--log", action="store_true", help="show the log of the bot on stderr")
    return parser.parse_args()


def main():
    args = parse()
    port, site = start_site(args)
    try:
        redirect_everything(port)
        sys.path.insert(0, args.repo)
        import requests

        from bolbot.clock import Clock
        from bolbot.config import Account, Config
        from bolbot.release import Release
        from bolbot.shop import BolShop
        from bolbot.stats import Stats

        code = "9900000000000001"
        accounts = [
            Account("Main", f"t{n}@example.com", "x", f"https://shop.example.com/{code}/", code, "INGBNL2A", 1, False, None)
            for n in range(args.tasks)
        ]
        settings = {"webHook": "", "delay": args.delay, "atcDelay": args.atc_delay, "timeOut": args.limit}
        clock = Clock()
        write = (lambda line: print(line, file=sys.stderr)) if args.log else (lambda line: None)
        release = Release(Config(settings, accounts, []), Stats(), clock, BolShop, write)
        done_at = []
        add_order = release.stats.add_order
        release.stats.add_order = lambda order: (done_at.append(time.time()), add_order(order))
        ready_at = []
        settled = {"monitor", "failed", "stopped", "success"}

        def restock():
            while len(release.tasks) < args.tasks or any(t.state.value not in settled for t in release.tasks):
                if time.time() - started > args.limit:
                    return clock.stop()
                time.sleep(0.005)
            ready_at.append(time.time())
            time.sleep(args.settle)
            requests.get("https://www.bol.com/_stock")

        started, cpu = time.time(), time.process_time()
        threading.Thread(target=restock, daemon=True).start()
        killer = threading.Timer(args.limit, clock.stop)
        killer.daemon = True
        killer.start()
        release.run_safe(accounts)
        ended = time.time()
        cpu = time.process_time() - cpu
        report = requests.get("https://www.bol.com/_report").json()
        stock_at = report["stock_at"]
        after = sorted(moment - stock_at for moment in done_at) if stock_at else []
        hot = [r for r in report["requests"] if stock_at and r[0] >= stock_at]
        print(
            json.dumps(
                {
                    "tasks": args.tasks,
                    "orders": len(after),
                    "failed": dict(release.stats.failed),
                    "all_ready_s": round(ready_at[0] - started, 3) if ready_at else None,
                    "first_order_s": round(after[0], 3) if after else None,
                    "median_order_s": round(statistics.median(after), 3) if after else None,
                    "last_order_s": round(after[-1], 3) if after else None,
                    "total_s": round(ended - started, 3),
                    "cpu_s": round(cpu, 3),
                    "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
                    "requests": len(report["requests"]),
                    "requests_after_restock": len(hot),
                    "connections": report["connections"] - 2,
                    "dropped": report["dropped"],
                    "retries": release.stats.retries,
                }
            )
        )
    finally:
        site.kill()


if __name__ == "__main__":
    main()
