import requests
from bs4 import BeautifulSoup
import json
import time
from colorama import Fore
from helpers import now

BASKET_URL = "https://www.bol.com/nl/nl/basket/"
REMOVE_ITEM_URL = "https://www.bol.com/nl/rnwy/basket/v1/items/"
MAX_RETRIES = 3
RETRY_BACKOFF = 2  # Exponential backoff (2^attempt)

def get_cart_item_ids(thread, session, proxy):
    """Retrieve all item IDs from the basket page on Bol.com"""
    try:
        response = session.get(BASKET_URL, proxies=proxy)
        
        if response.status_code != 200:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Failed to load basket page (Status: {response.status_code})")
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        
        # Find the script tag that contains the basket JSON data
        script_tag = soup.find("script", {"type": "application/json", "data-payload-id": "basket"})
        
        if not script_tag:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + "Basket JSON not found.")
            return []

        # Parse JSON inside the script tag
        basket_data = json.loads(script_tag.string)
        
        # Extract all item IDs from the 'itemRows' list
        item_ids = [item["id"] for item in basket_data.get("itemRows", [])]
        
        if item_ids:
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"Found item IDs: {item_ids}")
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + "No items found in the basket.")
        
        return item_ids

    except requests.RequestException as e:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Error fetching basket: {e}")
        return []
    except json.JSONDecodeError:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + "Failed to parse basket JSON.")
        return []

def clear_cart(thread, session, proxy):
    """Clear the shopping cart on Bol.com using DELETE requests with retries"""

    # Extract cookies dynamically
    cookies = {key: value for key, value in session.cookies.items()}
    headers = {
        "x-xsrf-token": cookies.get("XSRF-TOKEN", ""),
        "accept": "*/*",
        "accept-language": "nl-NL,nl;q=0.9,en-US;q=0.8,en;q=0.7",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "referer": BASKET_URL,
        "origin": "https://www.bol.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
    }

    # Get all item IDs
    item_ids = get_cart_item_ids(thread, session, proxy)
    
    if not item_ids:
        print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + "No items to remove.")
        return False

    for item_id in item_ids:
        remove_url = f"{REMOVE_ITEM_URL}{item_id}"

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = session.delete(remove_url, cookies=cookies, headers=headers, proxies=proxy)

                if response.status_code == 204:  # 204 No Content means successful deletion
                    print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"Removed item: {item_id}")
                    break  # Exit retry loop on success

                elif response.status_code == 403:  # Forbidden (Invalid session or CSRF issue)
                    print(f"[{now()}] [Task {thread}] " + Fore.RED + f"403 Forbidden - Possible session issue. Re-authentication needed.")
                    return False

                elif response.status_code == 429:  # Too Many Requests (Rate Limit)
                    print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + f"429 Too Many Requests - Rate limit hit. Retrying in {RETRY_BACKOFF ** attempt} seconds...")
                    time.sleep(RETRY_BACKOFF ** attempt)

                else:
                    print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Failed to remove item {item_id} (Status: {response.status_code})")
                    if attempt < MAX_RETRIES:
                        print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + f"Retrying {attempt}/{MAX_RETRIES}...")
                        time.sleep(RETRY_BACKOFF ** attempt)

            except requests.RequestException as e:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Error removing item {item_id}: {e}")
                if attempt < MAX_RETRIES:
                    print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + f"Retrying {attempt}/{MAX_RETRIES}...")
                    time.sleep(RETRY_BACKOFF ** attempt)
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Max retries reached. Failed to remove item: {item_id}")

    return True
