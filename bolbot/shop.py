"""The requests to bol.com, as they were in February 2025. Not maintained."""
import json
import re
import threading
from collections import namedtuple

import requests
from lxml import etree

from bolbot import endpoints
from bolbot.config import ROOT
from bolbot.errors import GiveUp, ProxyError, SiteError, SoldOut

SHOP = "bol.com"
DUMP = ROOT / "response_dump.html"
TIMEOUT = 10
# One page at a time. More is hardly faster, and with 100 tasks it takes almost twice the memory
PARSING = threading.Lock()
# Goes after an XPath to skip what a visitor never sees, like an example of an offer for the scripts
VISIBLE = "[not(ancestor::template or ancestor::script or ancestor::style)]"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "nl-NL,nl;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": endpoints.SHOP_REFERER,
}

Offer = namedtuple("Offer", "seller uid")
PaymentPlan = namedtuple("PaymentPlan", "id order_hash price")


class BolShop:
    """One session at the shop. Every task has its own."""

    def __init__(self, proxy, clock):
        self.clock = clock
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        # After every answer too, or requests still follows a redirect after a stop
        self.session.hooks["response"].append(lambda *args, **kwargs: clock.check_stop())
        self.use_proxy(proxy)

    def use_proxy(self, proxy):
        self.session.proxies = {"http": proxy.url, "https": proxy.url} if proxy.url else {}

    def request(self, method, url, **kwargs):
        """Send a request and turn everything that is not OK into an error."""
        self.clock.check_stop()
        try:
            response = self.session.request(method, url, timeout=TIMEOUT, **kwargs)
        except requests.exceptions.ProxyError:
            raise ProxyError("Proxy error") from None
        except requests.RequestException as error:
            # Only the type, the full text can have the proxy password in it
            raise SiteError(f"Request failed: {type(error).__name__}") from None
        if not response.ok:
            raise SiteError(f"Status {response.status_code} from {url}")
        return response

    def xsrf_header(self):
        return {"X-XSRF-TOKEN": self.session.cookies.get("XSRF-TOKEN", "")}

    def open_homepage(self):
        """Gets the first cookies."""
        self.request("GET", endpoints.HOME)

    def login(self, email, password):
        csrf, crv = self.get_login_tokens()
        response = self.request(
            "POST",
            endpoints.LOGIN_API,
            json={"j_username": email, "j_password": password, "_csrf": csrf, "crvtoken": crv},
            headers={"Origin": endpoints.LOGIN_ORIGIN, "Referer": endpoints.LOGIN_PAGE, "x-csrf-token": csrf},
        )
        if "captcha" in response.text.lower():
            raise GiveUp("Captcha asked")
        # The account page sends you back to the login page when you are not logged in
        if self.request("GET", endpoints.ACCOUNT_OVERVIEW).url != endpoints.ACCOUNT_OVERVIEW:
            raise SiteError("Could not login")

    def get_login_tokens(self):
        page = read_page(self.request("GET", endpoints.LOGIN_PAGE))
        inputs = page.xpath("//input[@aria-hidden='true' and @readonly]")
        if len(inputs) < 2:
            raise SiteError("Could not find the login tokens")
        return inputs[0].attrib["value"], inputs[1].attrib["value"]

    def get_basket(self):
        """The ids of all items in the basket."""
        page = read_page(self.request("GET", endpoints.BASKET))
        scripts = page.xpath("//script[@type='application/json' and @data-payload-id='basket']")
        if not scripts:
            raise SiteError("Could not find the basket")
        return [item["id"] for item in json.loads(scripts[0].text).get("itemRows", [])]

    def remove_item(self, item_id):
        headers = {**self.xsrf_header(), "Origin": endpoints.SHOP_ORIGIN, "Referer": endpoints.BASKET}
        self.request("DELETE", endpoints.BASKET_ITEMS + item_id, headers=headers)

    def get_offers(self, product_code):
        """Everyone who has the product in stock."""
        page = read_page(self.request("GET", endpoints.OFFERS.format(product_code=product_code)))
        offers = []
        for item in with_class("media", page.xpath("//ul[@id='offers']//li" + VISIBLE)):
            sellers = with_class("u-nosp", item.xpath(".//p" + VISIBLE))
            buttons = item.xpath(".//a[@data-test='add-to-basket']" + VISIBLE)
            if sellers and buttons:
                name = "".join(sellers[0].xpath(".//text()" + VISIBLE)).strip()
                offers.append(Offer(name, buttons[0].get("data-offer-uid")))
        return offers

    def add_to_cart(self, product_code, offer, quantity):
        params = {"productId": product_code, "offerUid": offer.uid, "quantity": quantity}
        self.request("GET", endpoints.ADD_TO_BASKET, params=params, headers={"Origin": endpoints.SHOP_ORIGIN})

    def open_checkout(self):
        response = self.request("GET", endpoints.CHECKOUT)
        if response.url.startswith(endpoints.BASKET):
            raise SoldOut("OOS on checkout")
        # The tokens are in hidden inputs, or else in a script. The price is always in a script.
        page = read_page(response)
        plan_id = find_input(page, "paymentPlanId") or find_text(r'"paymentPlanId":"(\d+)"', response)
        order_hash = find_input(page, "orderCandidateHash") or find_text(
            r'"orderCandidateHash":"([a-f0-9]+)"', response
        )
        price = find_text(r'"price":(\d+)', response)
        if not (plan_id and order_hash and price):
            DUMP.write_text(response.text, encoding="utf-8")
            raise SiteError(f"Could not find the payment tokens, saved the page in {DUMP.name}")
        return PaymentPlan(plan_id, order_hash, int(price))

    def set_bank(self, plan, bank):
        """Choose iDEAL with this bank. Returns the order number and the name of the bank."""
        data = {"paymentPlanId": plan.id, "paymentMethodType": "IDEAL", "bankId": bank}
        response = self.request("POST", endpoints.UPDATE_PAYMENT_METHOD, json=data)
        try:
            result = get_json(response)
            return result["orderNumber"], result["paymentPlanLines"][0].get("idealBankName", bank)
        except (KeyError, IndexError, TypeError):
            raise SiteError("Could not set the bank") from None

    def pay_with_afterpay(self, plan):
        """AfterPay is set in the account itself, so there is no bank and no step 2.

        Returns the order number. This places the order, so never send it twice.
        """
        try:
            response = self.send_payment_plan(plan)
        except SiteError as error:
            raise GiveUp(f"AfterPay failed, check your account for an order: {error}") from None
        number = re.search(r"orderNumber\W+(\d+)", response.text)
        return number.group(1) if number else "unknown"

    def execute_payment(self, plan, order_number):
        """Step 1 of the payment. Returns the hash and callback path for step 2."""
        response = self.send_payment_plan(plan, order_number)
        try:
            result = get_json(response)["data"]
            return result["hash"], result["callbackPath"]
        except (KeyError, TypeError):
            raise SiteError("Could not execute the payment") from None

    def send_payment_plan(self, plan, order_number=None):
        data = {
            "orderCandidateHash": plan.order_hash,
            "paymentPlanId": plan.id,
            "encryptedSecurityCode": "",
            "gaInstanceId": None,
        }
        return self.request(
            "POST",
            endpoints.EXECUTE_PAYMENT_PLAN,
            params={"ref": order_number},  # left out of the URL when there is no number yet
            json=data,
            headers=self.xsrf_header(),
        )

    def finish_payment(self, plan, payment_hash, callback_path):
        """Step 2 of the payment. Returns the iDEAL link."""
        data = {
            "payment-plan-id": plan.id,
            "client-callback-path": callback_path,
            "hash": payment_hash,
            "encrypted-security-code": "",
        }
        headers = {**self.xsrf_header(), "Origin": endpoints.SHOP_ORIGIN, "Referer": endpoints.CHECKOUT_REFERER}
        response = self.request("POST", endpoints.PAYMENT_EXECUTION, data=data, headers=headers)
        if "ideal" not in response.url:
            raise GiveUp("Payment failed")
        return response.url


def read_page(response):
    """The page as a tree of elements.

    This is lxml without BeautifulSoup, because that comes back to Python for every tag. Tasks that
    read a page at the same time then keep taking turns, which took far longer than the reading.
    Only search the tree with xpath(). In lxml 5.3.1 find() and iter() can miss everything on a
    page with a stray quote in a tag.
    """
    text = response.text.strip("\0") or " "  # a page with nothing or only NUL bytes is an error in lxml
    parser = etree.HTMLParser(huge_tree=True)  # huge_tree, or it stops at 256 tags deep
    with PARSING:
        parser.feed(text)
        page = parser.close()
    return etree.Element("html") if page is None else page  # None if there was nothing in it


def with_class(name, elements):
    return [element for element in elements if name in element.get("class", "").split()]


def find_input(page, name):
    fields = page.xpath("//input[@name=$name]", name=name)
    return fields[0].get("value") if fields else None


def find_text(pattern, response):
    match = re.search(pattern, response.text)
    return match.group(1) if match else None


def get_json(response):
    try:
        return response.json()
    except ValueError:
        raise SiteError("Expected JSON but got something else") from None


def find_shop_offer(offers):
    """The offer of the shop itself. The name has to match completely, "Bolder Deals" is not it."""
    for offer in offers:
        if offer.seller.lower() == SHOP:
            return offer
    return None
