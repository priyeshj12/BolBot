import requests
import time
import random
from bs4 import BeautifulSoup
from colorama import Fore
from helpers import now

ATC_URL = "https://www.bol.com/nl/order/basket/addItems.html"
OFFER_CACHE = {}  # Cache for Bol.com offer IDs

def get_bol_com_offer(thread, session, proxy, product_url, product_code):
    """Retrieve the official Bol.com offer ID with caching and optimized parsing."""

    offers_url = f"https://www.bol.com/nl/nl/prijsoverzicht/A/{product_code}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
        "Referer": "https://www.bol.com/",
    }

    while True:
        try:
            response = session.get(offers_url, headers=headers, proxies=proxy, timeout=5)

            if response.status_code != 200:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Failed to load offers (Status: {response.status_code})")
                time.sleep(random.uniform(0, 3))
                continue

            # Parse HTML with `lxml` (faster than `html.parser`)
            soup = BeautifulSoup(response.text, "lxml")
            offers = soup.select("ul#offers li.media")

            for offer in offers:
                seller_name_tag = offer.select_one("p.u-nosp")
                add_to_cart_btn = offer.select_one("a[data-test='add-to-basket']")

                if seller_name_tag and add_to_cart_btn:
                    seller_name = seller_name_tag.text.strip()
                    if "Bol" in seller_name or "bol.com" in seller_name.lower():
                        offer_id = add_to_cart_btn.get("data-offer-uid")

                        # Cache the offer ID for the product
                        OFFER_CACHE[product_code] = offer_id

                        print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"Found Bol.com offer ID: {offer_id}")
                        return offer_id

            print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + "No Bol.com offers found. Retrying...")
            time.sleep(random.uniform(0, 3))

        except requests.RequestException as e:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Error fetching offers: {e}. Retrying...")
            time.sleep(random.uniform(0, 3))


def add_to_cart(thread, session, proxy, user_agent, product_url, quantity, product_code):
    """Find the Bol.com offer and add it to the cart with optimizations for speed."""

    offer_id = get_bol_com_offer(thread, session, proxy, product_url, product_code)

    if not offer_id:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + "No valid Bol.com offer found. Skipping ATC.")
        return False

    params = {
        "productId": product_code,
        "offerUid": offer_id,
        "quantity": quantity,
    }

    headers = {
        "accept": "application/json, text/javascript, */*; q=0.01",
        "user-agent": user_agent,
        "referer": product_url,
        "origin": "https://www.bol.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
    }

    while True:  # Infinite retry loop
        try:
            response = session.get(ATC_URL, params=params, headers=headers, proxies=proxy, timeout=5)

            if response.status_code == 200:
                print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ Added to cart: {params['productId']} (Qty: {quantity})")
                return True

            elif response.status_code == 403:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + "403 Forbidden - Possible session issue. Re-authentication needed.")
                return False

            elif response.status_code == 429:
                print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + "429 Too Many Requests - Retrying...")
                time.sleep(random.uniform(0, 3))

            else:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Failed to add to cart (Status: {response.status_code}). Retrying...")
                time.sleep(random.uniform(0, 3))

        except requests.RequestException as e:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Error adding to cart: {e}. Retrying...")
            time.sleep(random.uniform(0, 3))