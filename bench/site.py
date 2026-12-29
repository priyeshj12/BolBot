"""A local copy of the site for measuring: real TLS, real sockets, made up pages.

Runs in its own process. Knobs: round trip time, time the server thinks, page size, basket
size and how often a connection drops halfway through an answer.
"""
import argparse
import asyncio
import json
import random
import ssl
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def filler(kilobytes):
    """Ordinary looking markup, because parsing time depends on the number of tags."""
    block = (
        '<div class="product-item"><a class="link" href="/p/1"><span class="t">Example text</span></a>'
        '<p class="price">12,99</p><input type="hidden" value="x"><img alt="" src="/i.png"></div>\n'
    )
    return block * (kilobytes * 1024 // len(block))


class Site:
    def __init__(self, args):
        self.args = args
        self.rng = random.Random(1)
        self.stock_at = None
        self.log = []  # (time, connection number, method, path)
        self.connections = 0
        self.dropped = 0
        rest = filler(args.page_kb)
        self.page = lambda inner: f"<html><head></head><body>{rest}{inner}</body></html>".encode()
        hidden = '<input aria-hidden="true" readonly value="%s">'
        self.login_page = self.page(hidden % "csrf" + hidden % "crv")
        items = json.dumps({"itemRows": [{"id": f"i{n}"} for n in range(args.basket)]})
        self.basket = self.page(f'<script type="application/json" data-payload-id="basket">{items}</script>')
        offer = '<li class="media"><p class="u-nosp">%s</p><a data-test="add-to-basket" data-offer-uid="%s"></a></li>'
        others = "".join(offer % (f"Seller {n}", n) for n in range(5))
        self.no_offers = self.page(f'<ul id="offers">{others}</ul>')
        self.offers = self.page(f'<ul id="offers">{others}{offer % ("bol.com", "own")}</ul>')
        self.checkout = self.page(
            '<input name="paymentPlanId" value="987"><input name="orderCandidateHash" value="abc123">'
            '<script>{"price":4999}</script>'
        )
        self.home = self.page("home")

    def answer(self, method, path):
        """Status, extra headers and body."""
        path = path.split("?")[0]
        if path == "/_stock":
            self.stock_at = time.time()
            return 200, "", b"{}"
        if path == "/_report":
            report = {
                "stock_at": self.stock_at,
                "connections": self.connections,
                "dropped": self.dropped,
                "requests": self.log,
            }
            return 200, "", json.dumps(report).encode()
        if path == "/wsp/login":
            return 200, "", self.login_page
        if path == "/nl/nl/basket/":
            return 200, "", self.basket
        if "/prijsoverzicht/" in path:
            in_stock = self.stock_at is not None and time.time() >= self.stock_at
            return 200, "", self.offers if in_stock else self.no_offers
        if path == "/nl/rnwy/checkout":
            return 200, "", self.checkout
        if path.endswith("/update-method"):
            return 200, "", b'{"orderNumber": "555", "paymentPlanLines": [{"idealBankName": "ING"}]}'
        if path.endswith("/execute-payment-plan"):
            return 200, "", b'{"data": {"hash": "h", "callbackPath": "/back"}}'
        if path == "/nl/payment-execution/":
            return 302, "Location: https://www.bol.com/ideal/pay\r\n", b""
        if path == "/nl/nl/":
            return 200, "Set-Cookie: XSRF-TOKEN=xsrf; Path=/\r\n", self.home
        return 200, "", b"{}"

    async def serve(self, reader, writer):
        number = self.connections = self.connections + 1
        try:
            while True:
                head = await reader.readuntil(b"\r\n\r\n")
                first, *lines = head.decode("latin1").split("\r\n")
                method, path, _ = first.split(" ")
                headers = {k.lower(): v.strip() for k, _, v in (line.partition(":") for line in lines)}
                if int(headers.get("content-length", 0)):
                    await reader.readexactly(int(headers["content-length"]))
                control = path.startswith("/_")
                if not control:
                    self.log.append((time.time(), number, method, path.split("?")[0]))
                    await asyncio.sleep(self.args.server_ms / 1000)
                status, extra, body = self.answer(method, path)
                answer = (
                    f"HTTP/1.1 {status} OK\r\nContent-Type: text/html; charset=utf-8\r\n{extra}"
                    f"Content-Length: {len(body)}\r\nConnection: keep-alive\r\n\r\n"
                ).encode() + body
                if not control and self.rng.random() < self.args.drop:
                    self.dropped += 1
                    writer.write(answer[: len(answer) // 2])
                    await writer.drain()
                    writer.transport.abort()
                    return
                writer.write(answer)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            writer.close()


async def pump(reader, writer, delay, mbit):
    """Copy bytes, each part arriving half a round trip later. Bandwidth is optional."""
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue()

    async def send():
        while (part := await queue.get()) is not None:
            arrives, data = part
            await asyncio.sleep(max(0, arrives - loop.time()))
            if data == b"abort":
                writer.transport.abort()
                return
            writer.write(data)
        writer.close()

    sender = asyncio.create_task(send())
    line_free = loop.time()
    try:
        while data := await reader.read(65536):
            line_free = max(line_free, loop.time()) + (len(data) * 8 / (mbit * 1e6) if mbit else 0)
            queue.put_nowait((line_free + delay, data))
        queue.put_nowait(None)
    except ConnectionError:
        queue.put_nowait((loop.time() + delay, b"abort"))
    await sender


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--rtt-ms", type=float, default=30)
    parser.add_argument("--server-ms", type=float, default=50)
    parser.add_argument("--page-kb", type=int, default=300)
    parser.add_argument("--basket", type=int, default=0)
    parser.add_argument("--drop", type=float, default=0)
    parser.add_argument("--mbit", type=float, default=0, help="bandwidth per connection, 0 is unlimited")
    args = parser.parse_args()
    site = Site(args)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(HERE / "certs" / "site.pem", HERE / "certs" / "site.key")
    inner = await asyncio.start_server(site.serve, "127.0.0.1", 0, ssl=context, limit=2**20, backlog=4096)
    inner_port = inner.sockets[0].getsockname()[1]

    async def relay(reader, writer):
        delay = args.rtt_ms / 2000
        await asyncio.sleep(2 * delay)  # the TCP handshake
        back_reader, back_writer = await asyncio.open_connection("127.0.0.1", inner_port)
        await asyncio.gather(
            pump(reader, back_writer, delay, args.mbit),
            pump(back_reader, writer, delay, args.mbit),
            return_exceptions=True,
        )

    outer = await asyncio.start_server(relay, "127.0.0.1", args.port, backlog=4096)
    print("ready", flush=True)
    async with outer:
        await outer.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
