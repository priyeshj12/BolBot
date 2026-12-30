"""The requests to bol.com, as they were in February 2025. Not maintained."""
import json
import re
import time
from collections import namedtuple

import requests
from bs4 import BeautifulSoup

from bolbot import endpoints
from bolbot.config import ROOT
from bolbot.errors import GiveUp, ProxyError, SiteError, SoldOut

SHOP = "bol.com"
DUMP = ROOT / "response_dump.html"
TIMEOUT = 10
# A router can forget a quiet connection after a few minutes without telling anyone, and then the next request
# waits for the whole TIMEOUT. Retries wait 16 seconds at most, so normally only a wait for stock takes over 30.
MAX_IDLE = 30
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

    def __init__(self, proxy):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.use_proxy(proxy)
        self.last_used = time.monotonic()

    def use_proxy(self, proxy):
        self.session.proxies = {"http": proxy.url, "https": proxy.url} if proxy.url else {}

    def request(self, method, url, **kwargs):
        """Send a request and turn everything that is not OK into an error."""
        if time.monotonic() - self.last_used > MAX_IDLE:
            self.session.close()  # only closes the connections, the cookies and headers stay
        try:
            response = self.session.request(method, url, timeout=TIMEOUT, **kwargs)
        except requests.exceptions.ProxyError:
            raise ProxyError("Proxy error") from None
        except requests.RequestException as error:
            # Only the type, the full text can have the proxy password in it
            raise SiteError(f"Request failed: {type(error).__name__}") from None
        finally:
            self.last_used = time.monotonic()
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
        soup = get_soup(self.request("GET", endpoints.LOGIN_PAGE))
        inputs = soup.find_all("input", {"aria-hidden": "true", "readonly": True})
        if len(inputs) < 2:
            raise SiteError("Could not find the login tokens")
        return inputs[0]["value"], inputs[1]["value"]

    def get_basket(self):
        """The ids of all items in the basket."""
        soup = get_soup(self.request("GET", endpoints.BASKET))
        script = soup.find("script", {"type": "application/json", "data-payload-id": "basket"})
        if not script:
            raise SiteError("Could not find the basket")
        return [item["id"] for item in json.loads(script.string).get("itemRows", [])]

    def remove_item(self, item_id):
        headers = {**self.xsrf_header(), "Origin": endpoints.SHOP_ORIGIN, "Referer": endpoints.BASKET}
        self.request("DELETE", endpoints.BASKET_ITEMS + item_id, headers=headers)

    def get_offers(self, product_code):
        """Everyone who has the product in stock."""
        soup = get_soup(self.request("GET", endpoints.OFFERS.format(product_code=product_code)))
        offers = []
        for item in soup.select("ul#offers li.media"):
            seller = item.select_one("p.u-nosp")
            button = item.select_one("a[data-test='add-to-basket']")
            if seller and button:
                offers.append(Offer(seller.text.strip(), button.get("data-offer-uid")))
        return offers

    def add_to_cart(self, product_code, offer, quantity):
        params = {"productId": product_code, "offerUid": offer.uid, "quantity": quantity}
        self.request("GET", endpoints.ADD_TO_BASKET, params=params, headers={"Origin": endpoints.SHOP_ORIGIN})

    def open_checkout(self):
        response = self.request("GET", endpoints.CHECKOUT)
        if response.url.startswith(endpoints.BASKET):
            raise SoldOut("OOS on checkout")
        # The tokens are in hidden inputs, or else in a script. The price is always in a script.
        soup = get_soup(response)
        plan_id = find_input(soup, "paymentPlanId") or find_text(r'"paymentPlanId":"(\d+)"', response)
        order_hash = find_input(soup, "orderCandidateHash") or find_text(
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


def get_soup(response):
    return BeautifulSoup(response.text, "lxml")


def find_input(soup, name):
    field = soup.find("input", {"name": name})
    return field.get("value") if field else None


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
