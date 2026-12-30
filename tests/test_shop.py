"""The real requests, answered with pages that look like the ones the bot was made for."""
import json
import sys
from io import BytesIO
from urllib.parse import parse_qs

import pytest
import requests

from bolbot import endpoints
from bolbot.clock import Clock
from bolbot.errors import GiveUp, ProxyError, SiteError, SoldOut
from bolbot.offers import Offer, PaymentPlan, find_shop_offer
from bolbot.proxies import Proxy
from bolbot.shop import BolShop, read_page

LOGIN_PAGE = """
<input aria-hidden="true" readonly value="csrf123"><input aria-hidden="true" readonly value="crv456">
"""
BASKET_PAGE = """
<script type="application/json" data-payload-id="basket">{"itemRows": [{"id": "a1"}, {"id": "b2"}]}</script>
"""
OFFERS_PAGE = """
<ul id="offers">
  <li class="media"><p class="u-nosp">Bolder Deals</p><a data-test="add-to-basket" data-offer-uid="111"></a></li>
  <li class="media"><p class="u-nosp"> bol.com </p><a data-test="add-to-basket" data-offer-uid="222"></a></li>
  <li class="media"><p class="u-nosp">Sold Out Shop</p></li>
</ul>
"""
OFFER = '<li class="media"><p class="u-nosp">{}</p><a data-test="add-to-basket" data-offer-uid="222"></a></li>'
CHECKOUT_PAGE = '<script>{"paymentPlanId":"987","orderCandidateHash":"abc123","price":4999}</script>'
PLAN = PaymentPlan("987", "abc123", 4999)


class FakeAnswers(requests.adapters.BaseAdapter):
    """Answers requests from a list instead of the internet."""

    def __init__(self):
        super().__init__()
        self.answers = []
        self.requests = []

    def add(self, text="", status=200, url=None, error=None):
        self.answers.append((text, status, url, error))

    def send(self, request, **kwargs):
        self.requests.append(request)
        text, status, url, error = self.answers.pop(0)
        if error:
            raise error
        response = requests.Response()
        response.status_code = status
        response.raw = BytesIO(text.encode())
        response.encoding = "utf-8"
        response.url = url or request.url
        response.request = request
        return response

    def close(self):
        pass


@pytest.fixture
def site():
    return FakeAnswers()


@pytest.fixture
def shop(site):
    shop = BolShop(Proxy(), Clock())
    shop.session.mount("https://", site)
    return shop


def test_login(shop, site):
    site.add(LOGIN_PAGE)
    site.add("{}")
    site.add("Account")
    shop.login("me@example.com", "secret")
    page, login, account = site.requests
    assert (page.url, login.url, account.url) == (
        endpoints.LOGIN_PAGE,
        endpoints.LOGIN_API,
        endpoints.ACCOUNT_OVERVIEW,
    )
    assert json.loads(login.body) == {
        "j_username": "me@example.com",
        "j_password": "secret",
        "_csrf": "csrf123",
        "crvtoken": "crv456",
    }


def test_login_with_wrong_password(shop, site):
    site.add(LOGIN_PAGE)
    site.add("{}")
    site.add(url=endpoints.LOGIN_PAGE)
    with pytest.raises(SiteError, match="Could not login"):
        shop.login("me@example.com", "wrong")


def test_captcha_stops_the_task(shop, site):
    site.add(LOGIN_PAGE)
    site.add('{"error": "CAPTCHA required"}')
    with pytest.raises(GiveUp, match="Captcha asked"):
        shop.login("me@example.com", "secret")


def test_basket(shop, site):
    site.add(BASKET_PAGE)
    site.add(status=204)
    shop.session.cookies.set("XSRF-TOKEN", "xsrf")
    assert shop.get_basket() == ["a1", "b2"]
    shop.remove_item("a1")
    assert site.requests[1].method == "DELETE"
    assert site.requests[1].url == endpoints.BASKET_ITEMS + "a1"
    assert site.requests[1].headers["X-XSRF-TOKEN"] == "xsrf"


def test_offers_and_add_to_cart(shop, site):
    site.add(OFFERS_PAGE)
    site.add("{}")
    offers = shop.get_offers("1234567890")
    assert offers == [Offer("Bolder Deals", "111"), Offer("bol.com", "222")]
    assert find_shop_offer(offers).uid == "222"
    assert find_shop_offer(offers[:1]) is None
    shop.add_to_cart("1234567890", offers[1], 2)
    assert site.requests[0].url == endpoints.OFFERS.format(product_code="1234567890")
    assert parse_qs(site.requests[1].url.split("?")[1]) == {
        "productId": ["1234567890"],
        "offerUid": ["222"],
        "quantity": ["2"],
    }


@pytest.mark.parametrize(
    "name",
    [
        " \n bol.com\u00a0",
        "b&#111;l.com",
        "<b>bol</b><i>.com</i>",
        "bol<!-- not a seller -->.com",
        "bol.com<script>var seller</script>",
        "bol.com<style>p {}</style><template>Seller</template>",
    ],
)
def test_name_of_the_seller(shop, site, name):
    site.add(f'<ul id="offers">{OFFER.format(name)}</ul>')
    assert shop.get_offers("1234567890") == [Offer("bol.com", "222")]


@pytest.mark.parametrize(
    "page",
    [
        # Not neat, but a browser can read it
        "<UL ID=offers><LI CLASS=media><P CLASS=u-nosp>bol.com</P><A DATA-TEST=add-to-basket DATA-OFFER-UID=222>",
        """<ul id="offers"><li class='big\n\tmedia  x'><p class="x u-nosp">bol.com
        <a data-offer-uid="222" href="#" data-test="add-to-basket">""",
        # Stray characters in a tag
        f'<ul id="offers""><li class="big"">{OFFER.format("bol.com")}</ul>',
        f'<ul id="offers" {{><li class="big"\0>{OFFER.format("bol.com")}</ul>',
        # Things before the offers
        f'<?xml version="1.0" encoding="iso-8859-1"?><ul id="offers">{OFFER.format("bol.com")}</ul>',
        f'\ufeff<!DOCTYPE html><ul id="offers">{OFFER.format("bol.com")}</ul>',
        f'{"<div>" * 400}<ul id="offers">{OFFER.format("bol.com")}</ul>',
        # An example for the scripts of the page
        f'<ul id="offers"><template>{OFFER.format("{seller}")}</template>{OFFER.format("bol.com")}</ul>',
    ],
)
def test_offer_on_a_messy_page(shop, site, page):
    site.add(page)
    assert shop.get_offers("1234567890") == [Offer("bol.com", "222")]


@pytest.mark.parametrize(
    "page",
    [
        f'<ol id="offers">{OFFER.format("bol.com")}</ol>',
        f'<ul id="other-offers">{OFFER.format("bol.com")}</ul>',
        f'<!-- <ul id="offers">{OFFER.format("bol.com")}</ul> -->',
        f'<ul id="offers">{OFFER.format("bol.com").replace("media", "media-old")}</ul>',
        f'<ul id="offers">{OFFER.format("bol.com").replace("u-nosp", "")}</ul>',
        f'<ul id="offers">{OFFER.format("bol.com").replace("add-to-basket", "sold-out")}</ul>',
    ],
)
def test_not_an_offer(shop, site, page):
    site.add(page)
    assert shop.get_offers("1234567890") == []


def test_tokens_with_special_characters(shop, site):
    site.add(
        '<input value="no" aria-hidden="true"><input value="no" readonly>'
        '<input value="a&amp;b+/=" readonly="readonly" aria-hidden="true">'
        "<input readonly value='\u00e9\"' aria-hidden=true>"
    )
    assert shop.get_login_tokens() == ("a&b+/=", '\u00e9"')


def test_basket_with_special_characters(shop, site):
    site.add(
        '<script type="application/json" data-payload-id="menu">{}</script>'
        '<script data-payload-id="basket" type="application/json">\n'
        '{"itemRows": [{"id": "<b>&amp;\u00e9</b>"}]}</script>'
    )
    assert shop.get_basket() == ["<b>&amp;\u00e9</b>"]


def test_checkout(shop, site):
    site.add(CHECKOUT_PAGE)
    assert shop.open_checkout() == PLAN


def test_checkout_with_inputs(shop, site):
    site.add(
        '<input name="paymentPlanId" value="987"><input name="orderCandidateHash" value="abc123">'
        '<script>{"price":4999}</script>'
    )
    assert shop.open_checkout() == PLAN


@pytest.mark.parametrize("empty", ['<input name="paymentPlanId">', '<input name="paymentPlanId" value="">'])
def test_checkout_with_an_empty_input(shop, site, empty):
    site.add(empty + CHECKOUT_PAGE)
    assert shop.open_checkout() == PLAN


def test_unknown_checkout_page_is_saved(shop, site, monkeypatch, tmp_path):
    monkeypatch.setattr("bolbot.shop.DUMP", tmp_path / "dump.html")
    site.add("<html>Something new</html>")
    with pytest.raises(SiteError, match=r"saved the page in dump\.html"):
        shop.open_checkout()
    assert "Something new" in (tmp_path / "dump.html").read_text(encoding="utf-8")


def test_sold_out_on_checkout(shop, site):
    site.add(url=endpoints.BASKET)
    with pytest.raises(SoldOut):
        shop.open_checkout()


def test_payment(shop, site):
    site.add('{"orderNumber": "555", "paymentPlanLines": [{"idealBankName": "ING"}]}')
    site.add('{"data": {"hash": "h", "callbackPath": "/back"}}')
    site.add(url="https://ideal.example.com/pay")
    number, bank_name = shop.set_bank(PLAN, "INGBNL2A")
    payment_hash, callback = shop.execute_payment(PLAN, number)
    assert (number, bank_name) == ("555", "ING")
    assert shop.finish_payment(PLAN, payment_hash, callback) == "https://ideal.example.com/pay"
    bank, execute, finish = site.requests
    assert json.loads(bank.body)["bankId"] == "INGBNL2A"
    assert execute.url == endpoints.EXECUTE_PAYMENT_PLAN + "?ref=555"
    assert parse_qs(finish.body)["client-callback-path"] == ["/back"]


def test_afterpay_is_one_request_without_a_bank(shop, site):
    site.add('{"messages": [{"statusText": "/checkout/paid.html?orderNumber=777"}]}')
    assert shop.pay_with_afterpay(PLAN) == "777"
    assert [request.url for request in site.requests] == [endpoints.EXECUTE_PAYMENT_PLAN]


def test_afterpay_is_never_sent_twice(shop, site):
    site.add(status=503)
    with pytest.raises(GiveUp, match="check your account"):
        shop.pay_with_afterpay(PLAN)
    assert len(site.requests) == 1


def test_failed_payment_is_not_a_success(shop, site):
    site.add(url=endpoints.CHECKOUT)
    with pytest.raises(GiveUp, match="Payment failed"):
        shop.finish_payment(PLAN, "h", "/back")


@pytest.mark.parametrize(
    "step", ["get_login_tokens", "get_basket"]
)
def test_unknown_page_gives_a_clear_error(shop, site, step):
    site.add("<html>Something new</html>")
    with pytest.raises(SiteError, match="Could not find"):
        getattr(shop, step)()


@pytest.mark.parametrize("page", ["", " \n", "\0", "<!DOCTYPE html>", "<!-- nothing -->", "Down for maintenance"])
def test_page_without_tags(shop, site, page, monkeypatch, tmp_path):
    monkeypatch.setattr("bolbot.shop.DUMP", tmp_path / "dump.html")
    for step in (shop.get_login_tokens, shop.get_basket, shop.open_checkout):
        site.add(page)
        with pytest.raises(SiteError, match="Could not find"):
            step()
    site.add(page)
    assert shop.get_offers("1234567890") == []


def test_big_page_is_read_in_one_go():
    """Coming back to Python for every tag is what made tasks slow each other down."""
    response = requests.Response()
    response._content = b"<p>text</p>" * 10_000
    response.encoding = "utf-8"
    calls = []
    sys.setprofile(lambda frame, event, value: calls.append(event))
    try:
        page = read_page(response)
    finally:
        sys.setprofile(None)
    assert len(page.xpath("//p")) == 10_000
    assert len(calls) < 1000


def test_bad_status(shop, site):
    site.add(status=429)
    with pytest.raises(SiteError, match="Status 429"):
        shop.open_homepage()


def test_proxy_password_is_never_in_an_error(site):
    shop = BolShop(Proxy("192.0.2.1", "80", "user", "hunter2"), Clock())
    shop.session.mount("https://", site)
    site.add(error=requests.exceptions.ProxyError("http://user:hunter2@192.0.2.1:80"))
    site.add(error=requests.exceptions.ConnectTimeout("http://user:hunter2@192.0.2.1:80"))
    for expected in (ProxyError, SiteError):
        with pytest.raises(expected) as error:
            shop.open_homepage()
        assert "hunter2" not in str(error.value)
