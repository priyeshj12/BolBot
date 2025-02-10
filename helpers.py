import random, string, re
from datetime import datetime
import requests
import time
import threading
import queue
from colorama import Fore
import settings
import csv
import os

# Define CSV file name
CHECKOUT_CSV_FILE = "successful_checkouts.csv"
GEN_CSV_FILE = "generated_accounts.csv"

def now():
    return datetime.now().strftime("%H:%M:%S")

def get_random_string(stringLength=random.randint(6,17)):
    lettersAndDigits = string.ascii_letters + string.digits
    randomstring = ''.join((random.choice(lettersAndDigits) for i in range(stringLength)))
    return randomstring

def generate_crvtoken():
    """Generate a crvtoken similar to the JavaScript logic."""
    return str(random.random()).replace("0.", "")


def get_product_code(url):
    """Get the product code from a Bol.com product URL."""
    return re.search(r'(\d{10,})', url).group(1)

import requests
import time
from colorama import Fore

def solve_captcha(thread_id, random_proxy, capmonster_key, URL, site_key, retries=3):
    """
    Solve the reCAPTCHA v2 challenge using CapMonster Cloud API with proxy support.

    Args:
        thread_id (int): Unique thread identifier for logging.
        random_proxy (str | dict): Proxy string in "host:port:user:pass" or a dictionary.
        capmonster_key (str): CapMonster API key.
        URL (str): The website URL where the captcha needs to be solved.
        site_key (str): The reCAPTCHA v2 site key for the target website.
        retries (int): Number of retries before failing.

    Returns:
        str: Solved captcha token or None if failed.
    """
    capmonster_url = "https://api.capmonster.cloud/createTask"
    result_url = "https://api.capmonster.cloud/getTaskResult"

    # **Ensure proxy is formatted correctly**
    if isinstance(random_proxy, dict):
        # Convert dictionary proxy to string format
        proxy_url = random_proxy.get("http") or random_proxy.get("https")
        if proxy_url:
            proxy_parts = proxy_url.replace("http://", "").replace("https://", "").split("@")
            if len(proxy_parts) == 2:
                random_proxy = proxy_parts[1]  # user:pass@host:port -> host:port
            else:
                random_proxy = proxy_parts[0]  # host:port format

    # **Extract proxy details from string**
    proxy_host, proxy_port, proxy_user, proxy_pass = None, None, None, None
    if random_proxy and isinstance(random_proxy, str):
        try:
            proxy_parts = random_proxy.split(":")
            if len(proxy_parts) == 4:  # user:pass@host:port
                proxy_host, proxy_port, proxy_user, proxy_pass = proxy_parts
            elif len(proxy_parts) == 2:  # No authentication
                proxy_host, proxy_port = proxy_parts
            else:
                raise ValueError("Invalid proxy format")

            proxy_port = int(proxy_port)  # Convert port to integer
        except ValueError:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "❌ Invalid proxy format.")
            return None

    for attempt in range(1, retries + 1):
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.BLUE + f"🔄 Attempt {attempt}/{retries}: Creating captcha-solving task...")

        task_payload = {
            "clientKey": capmonster_key,
            "task": {
                "type": "RecaptchaV2Task",
                "websiteURL": URL,
                "websiteKey": site_key,
                "proxyType": "http",  # Modify if using SOCKS4/SOCKS5
                "proxyAddress": proxy_host,
                "proxyPort": proxy_port,
                "proxyLogin": proxy_user or "",
                "proxyPassword": proxy_pass or "",
            }
        }

        try:
            response = requests.post(capmonster_url, json=task_payload, timeout=30).json()

            if response.get("errorId") == 0:
                task_id = response["taskId"]
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + f"✅ Captcha task created successfully! Task ID: {task_id}")

                # Wait for the solution
                start_time = time.time()
                while True:
                    time.sleep(3)
                    result = requests.post(result_url, json={"clientKey": capmonster_key, "taskId": task_id}, timeout=30).json()

                    if result.get("errorId") == 0 and result.get("status") == "ready":
                        captcha_solution = result["solution"]["gRecaptchaResponse"]
                        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + "✅ Captcha solved successfully!")
                        return captcha_solution

                    if time.time() - start_time > 180:  # Timeout after 3 minutes
                        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "❌ Captcha solving took too long!")
                        break

            else:
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"⚠️ Captcha task creation failed: {response.get('errorDescription')}")

        except requests.RequestException as e:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"❌ Error contacting CapMonster: {e}")

        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.YELLOW + f"🔄 Retrying captcha solving... ({attempt}/{retries})")

    print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "❌ Failed to solve captcha after all retries.")
    return None  # Return None after exhausting all retries



def save_successful_checkout(ordernumber, product_code, ideal_url, price, quantity, email):
    """Saves a successful checkout to a CSV file."""
    
    file_exists = os.path.isfile(CHECKOUT_CSV_FILE)
    
    with open(CHECKOUT_CSV_FILE, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        
        # Write headers if file is new
        if not file_exists:
            writer.writerow(["Timestamp", "Order Number", "Product Code", "Price", "Quantity", "Email", "Payment URL"])
        
        # Write order details
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), ordernumber, product_code, price, quantity, email, ideal_url])
    
    print(f"[{now()}] " + Fore.GREEN + f"✅ Checkout saved to CSV: {ordernumber}")

def send_discord_embed(ordernumber, product_code, ideal_url, price, quantity, email, product_url, mode, webhook):
    """
    Sends a Discord webhook notification immediately.
    
    If rate-limited, logs a warning and saves to CSV.
    """
    
    # Ensure iDEAL URL is valid
    if not isinstance(ideal_url, str) or not ideal_url.startswith("http"):
        print(ideal_url)
        time.sleep(1000)
        print(f"[{now()}] " + Fore.RED + "❌ Invalid iDEAL URL. Setting to 'Unavailable'.")
        ideal_url = "Unavailable"

    embed_data = {
        "username": "Bol.com Payment Bot",
        "avatar_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Bol.com_logo.svg/1200px-Bol.com_logo.svg.png",
        "embeds": [
            {
                "title": "🛒 New Order logged!",
                "color": 5814783,  # Blue embed color
                "fields": [
                    {"name": "📦 Order Number", "value": f"`{ordernumber}`", "inline": True},
                    {"name": "📦 Product Code", "value": f"`{product_code}`", "inline": True},
                    {"name": "💰 Price", "value": f"€{price:.2f}", "inline": True},
                    {"name": "🔢 Quantity", "value": f"{quantity}", "inline": True},
                    {"name": "📧 Email", "value": f"`{email}`", "inline": False},
                    {"name": "🔗 iDEAL Payment URL", "value": f"[Click to Pay]({ideal_url})" if ideal_url != "Unavailable" else "Unavailable", "inline": False},
                    {"name": "🔗 Product URL", "value": f"[Click to see]({product_url})" if product_url != "Unavailable" else "Unavailable", "inline": True},
                    {"name": "🚀  Mode", "value": f"`{mode}`", "inline": True}
                ],
                "footer": {
                    "text": f"Sent at {now()}",
                    "icon_url": "https://cdn.discordapp.com/emojis/728240001418133505.webp?"
                }
            }
        ]
    }

    try:
        print(f"[{now()}] " + Fore.BLUE + "📤 Sending Discord Notification...")
        response = requests.post(webhook, json=embed_data)

        if response.status_code == 204:
            print(f"[{now()}] " + Fore.GREEN + "✅ Discord notification sent successfully!")
            save_successful_checkout(ordernumber, product_code, ideal_url, price, quantity, email)

        elif response.status_code == 429:
            retry_after = response.json().get("retry_after", 1)
            print(f"[{now()}] " + Fore.YELLOW + f"⚠️ Rate limited. Discord Webhook is overloaded. Retry after {retry_after} seconds.")
            save_successful_checkout(ordernumber, product_code, ideal_url, price, quantity, email)

        else:
            print(f"[{now()}] " + Fore.RED + f"⚠️ Failed to send Discord notification. Status: {response.status_code}, Response: {response.text}")
            save_successful_checkout(ordernumber, product_code, ideal_url, price, quantity, email)

    except requests.RequestException as e:
        print(f"[{now()}] " + Fore.RED + f"❌ Discord Webhook Error: {e}")
        save_successful_checkout(ordernumber, product_code, ideal_url, price, quantity, email)


def save_generated_account(thread, email, password, first_name, last_name, street, house_number, postal_code, city, telephone):
    """
    Saves the successfully generated account details to a CSV file.
    """
    file_exists = os.path.isfile(GEN_CSV_FILE)
    

    with open(GEN_CSV_FILE, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        # Write header only if the file doesn't exist
        if not file_exists:
            writer.writerow(["Email", "Password", "First Name", "Last Name", "Street", "House Number", "Postal Code", "City", "Phone Number", "Generated At"])

        writer.writerow([email, password, first_name, last_name, street, house_number, postal_code, city, telephone, now()])
    
    print(f"[{now()}] [Task {thread}] " + Fore.GREEN + "✅ Account saved to CSV!")