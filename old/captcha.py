"""Old code from February 2025, left as it was. It is not used by the bot and does not run on its own."""
import time

import requests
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
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "Invalid proxy format.")
            return None

    for attempt in range(1, retries + 1):
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.BLUE + f"Attempt {attempt}/{retries}: Creating captcha-solving task...")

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
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + f"Captcha task created successfully! Task ID: {task_id}")

                # Wait for the solution
                start_time = time.time()
                while True:
                    time.sleep(3)
                    result = requests.post(result_url, json={"clientKey": capmonster_key, "taskId": task_id}, timeout=30).json()

                    if result.get("errorId") == 0 and result.get("status") == "ready":
                        captcha_solution = result["solution"]["gRecaptchaResponse"]
                        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + "Captcha solved successfully!")
                        return captcha_solution

                    if time.time() - start_time > 180:  # Timeout after 3 minutes
                        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "Captcha solving took too long!")
                        break

            else:
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"Captcha task creation failed: {response.get('errorDescription')}")

        except requests.RequestException as e:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"Error contacting CapMonster: {e}")

        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.YELLOW + f"Retrying captcha solving... ({attempt}/{retries})")

    print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "Failed to solve captcha after all retries.")
    return None  # Return None after exhausting all retries
