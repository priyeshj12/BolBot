import requests, re, json
from bs4 import BeautifulSoup  # type: ignore
import time
from colorama import Fore
from helpers import now  # type: ignore
from . import checkout

MAX_RETRIES = 5

PAYMENT_URL = "https://www.bol.com/nl/rnwy/checkout"
UPDATE_PAYMENT_URL = "https://www.bol.com/nl/rnwy/v2/checkout/payments/plans/update-method"
EXECUTE_PAYMENT_URL = "https://www.bol.com/nl/rnwy/checkout/command/execute-payment-plan"
FINALIZE_PAYMENT_URL = "https://www.bol.com/nl/payment-execution/"

def scraping_payment_tokens(thread, session, proxy):
    """
    Scrape paymentPlanId and orderCandidateHash from the checkout page.
    If redirected to the basket, the product is sold out, and checkout should restart.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Referer": "https://www.bol.com/"
    }

    try:
        response = session.get(PAYMENT_URL, headers=headers, proxies=proxy, timeout=5, allow_redirects=True)

        # Detect if redirected to the basket (sold-out case)
        if response.url.startswith("https://www.bol.com/nl/nl/basket/"):
            print(f"[{now()}] " + Fore.YELLOW + "⚠️ Product removed from cart (sold out). Restarting checkout...")
            checkout.run_checkout(thread, session, proxy)  # Restart checkout module
            return None

        soup = BeautifulSoup(response.text, "html.parser")

        # Debugging: Print all input fields
        all_inputs = soup.find_all("input")
        print(f"[{now()}] [Task {thread}] 🔎 Found {len(all_inputs)} input fields.")

        # Extract paymentPlanId
        payment_plan_input = soup.find("input", {"name": "paymentPlanId"})
        payment_plan_id = payment_plan_input["value"] if payment_plan_input else None

        # Extract orderCandidateHash
        order_candidate_input = soup.find("input", {"name": "orderCandidateHash"})
        order_candidate_hash = order_candidate_input["value"] if order_candidate_input else None

        # Alternative: Extract from JSON in scripts
        if not payment_plan_id or not order_candidate_hash:
            scripts = soup.find_all("script")
            for script in scripts:
                if "paymentPlanId" in script.text and "orderCandidateHash" in script.text:
                    print(f"[{now()}] [Task {thread}] 🔎 Fallback: Found payment tokens in script.")
                    payment_plan_id = re.search(r'"paymentPlanId":"(\d+)"', script.text).group(1)
                    order_candidate_hash = re.search(r'"orderCandidateHash":"([a-f0-9]+)"', script.text).group(1)
                    price = re.search(r'"price":(\d+)', script.text).group(1)
                    if payment_plan_id and order_candidate_hash:
                        print(f"[{now()}] [Task {thread}] 🔎 Extracted payment tokens from script.")
                        break

        if payment_plan_id and order_candidate_hash:
            return {"paymentPlanId": payment_plan_id, "orderCandidateHash": order_candidate_hash, "price": price}
        else:
            print(f"[{now()}] " + Fore.RED + "⚠️ Failed to extract payment tokens. Dumping response...")
            with open("response_dump.html", "w", encoding="utf-8") as f:
                f.write(response.text)
            return None

    except requests.RequestException as e:
        print(f"[{now()}] " + Fore.RED + f"❌ Error fetching checkout page: {e}")
        return None

def set_payment(thread, session, proxy, user_agent, bank_id, payment_plan_id):
    """
    Set the payment method and bank.
    """
    headers = {
        "User-Agent": user_agent,
        "Content-Type": "application/json",
    }

    # Step 2: Set Payment Method (Bank)
    payment_method_data = {
        "paymentPlanId": payment_plan_id,
        "paymentMethodType": "IDEAL",
        "bankId": bank_id  # Example: "INGBNL2A"
    }

    try:
        response = session.post(UPDATE_PAYMENT_URL, json=payment_method_data, headers=headers, proxies=proxy)
        response_json = json.loads(response.text)
        if response.status_code == 200:
            order_number, ideal_bank_name = response_json.get("orderNumber"), response_json["paymentPlanLines"][0].get("idealBankName")
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ Payment method {ideal_bank_name} set successfully!")
            return order_number
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Failed to set payment method. Response: {response.text}")
            return False
    except requests.RequestException as e:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + f"❌ Error setting payment method: {e}")
        return False


def execute_payment(thread, session, proxy, payment_plan_id, order_hash, client_callback_path):
    """
    Final step to execute payment on Bol.com with retries.

    Args:
        thread (int): Thread ID for logging.
        session (requests.Session): Active session with cookies.
        proxy (dict): Proxy settings.
        payment_plan_id (str): Payment plan ID.
        order_hash (str): Order hash for verification.
        client_callback_path (str): Callback path.

    Returns:
        bool: True if successful, False otherwise.
    """
    execute_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": "https://www.bol.com/nl/nl/rnwy/checkout",
        "Origin": "https://www.bol.com",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }

    # Get cookies from session and add to headers
    cookies_dict = session.cookies.get_dict()

    # Add XSRF-TOKEN manually if present in cookies
    if "XSRF-TOKEN" in cookies_dict:
        execute_headers["X-XSRF-TOKEN"] = cookies_dict["XSRF-TOKEN"]

    execute_headers["Cookie"] = "; ".join([f"{key}={value}" for key, value in cookies_dict.items()])

    data = {
        "payment-plan-id": payment_plan_id,
        "client-callback-path": client_callback_path,
        "hash": order_hash,
        "encrypted-security-code": "",
    }

    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"🔄 Attempt {retry_count + 1}/{MAX_RETRIES}: Executing payment...")

            response = session.post(
                "https://www.bol.com/nl/payment-execution/",  # FINALIZE_PAYMENT_URL
                headers=execute_headers,
                data=data,  # ✅ Ensure this is sent as form data
                proxies=proxy,
                cookies=cookies_dict  # ✅ Ensure session cookies are passed
            )

            print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"🔗 Response URL: {response.url} | Status Code: {response.status_code}")

            if "ideal" in response.url:
                print(f"[{now()}] [Task {thread}] " + Fore.GREEN + "✅ Payment executed successfully!")
                return response.url  # Success

            elif response.status_code == 403:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + "🚫 403 Forbidden - Possible bot detection! Retrying...")
                retry_count += 1
                time.sleep(2 ** retry_count)  # Exponential backoff (2, 4, 8, 16, 32 sec)
                continue

            elif response.status_code == 404:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ 404 Not Found - URL might be incorrect!")
                return False  # Stop retrying for 404

            else:
                print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Payment execution failed. Response: {response.text}")
                return False  # Stop retrying for other failures

        except requests.RequestException as e:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"❌ Request error: {e}. Retrying...")
            retry_count += 1
            time.sleep(2 ** retry_count)  # Exponential backoff

    print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ Payment execution failed after max retries!")
    return False  # If all retries fail
    

def payment(thread, session, proxy, user_agent, start_time, email, url, webhook, bank, afterpay, password):
    """
    1. Scrape payment tokens.
    2. Set payment method/bank.
    3. Execute payment.
    """
    print(f"[{now()}] [Task {thread}] " + Fore.BLUE + "🔄 Fetching payment tokens...")

    tokens = scraping_payment_tokens(thread, session, proxy)
    if not tokens:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ Payment aborted: Failed to fetch tokens.")
        return False

    payment_plan_id = tokens["paymentPlanId"]
    order_candidate_hash = tokens["orderCandidateHash"]
    price = tokens["price"]

    # Set payment method
    ordernumber = set_payment(thread, session, proxy, user_agent, bank, payment_plan_id)

    # Execute payment
    execute_headers = {
        "User-Agent": user_agent,
        "Content-Type": "application/json;charset=utf-8",
        "x-xsrf-token": session.cookies.get("XSRF-TOKEN", ""),
    }

    # Get cookies from the session
    cookies_dict = session.cookies.get_dict()

    # Update execute_headers with 'Cookie' string format
    execute_headers["Cookie"] = "; ".join([f"{key}={value}" for key, value in cookies_dict.items()])

    json_data = {
        "orderCandidateHash": order_candidate_hash,
        "paymentPlanId": payment_plan_id,
        "encryptedSecurityCode": "",
        "gaInstanceId": None,
    }

    params = {
        'ref': f'{ordernumber}',
    }

    try:
        print(f"[{now()}] [Task {thread}] " + Fore.BLUE + "🔄 Executing payment (1/2)...")
        response = session.post(EXECUTE_PAYMENT_URL, params = params, json=json_data, headers=execute_headers, proxies=proxy, cookies = cookies_dict)
        elapsed_time = time.time() - start_time
        if response.status_code == 200:
            json_data = json.loads(response.text)
            hash = json_data['data']['hash']
            callbackPath = json_data['data']['callbackPath']
            print(f"[{now()}] [Task {thread}] " + Fore.BLUE + "🔄 Executing payment (2/2)...")
            payment_url = execute_payment(thread, session, proxy, payment_plan_id, hash, callbackPath)
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ Payment successful! (Time: {elapsed_time:.2f}s)")
            return ordernumber, payment_url, float(int(price) / 100)
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Payment failed. Response: {response.text}")
            return False
    except requests.RequestException as e:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + f"❌ Payment error: {e}")
        return False
