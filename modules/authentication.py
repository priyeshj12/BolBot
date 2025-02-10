import requests
import time
from bs4 import BeautifulSoup
import json
from colorama import Fore
from helpers import now

def initialize_session(thread, session, proxy, timeout=10, max_retries=3):
    """Make an initial request to establish session cookies before login, with retry logic."""
    
    pre_url = "https://www.bol.com/nl/nl/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "accept": "*/*",
        "accept-language": "nl-NL,nl;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    for attempt in range(1, max_retries + 1):
        try:
            response = session.get(pre_url, headers=headers, proxies=proxy, timeout=timeout)
            
            if response.status_code == 200:
                print(f"[{now()}] [Task {thread}] " + Fore.GREEN + "✅ Pre-request to Bol.com successful. Session initialized.")
                return True
            
            print(f"[{now()}] [Task {thread}]" + Fore.RED + f"⚠️ Pre-request failed (Status: {response.status_code}). Retrying {attempt}/{max_retries}...")
        
        except requests.RequestException as e:
            print(f"[{now()}] [Task {thread}]" + Fore.RED + f"❌ Error in pre-request: {e}. Retrying {attempt}/{max_retries}...")

        time.sleep(2 ** attempt)  # Exponential backoff (2s, 4s, 8s)

    print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ All retry attempts failed. Could not initialize session.")
    return False  # Return False after max retries


def get_login_tokens(thread, session, url, headers, proxy, timeout):
    """Fetch the login page and extract CSRF and CRV token dynamically from HTML."""
    
    try:
        response = session.get(url, headers=headers, proxies=proxy, timeout=timeout)
        
        if response.status_code != 200:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Failed to fetch login page (Status: {response.status_code})")
            return None, None

        # Parse HTML with BeautifulSoup
        soup = BeautifulSoup(response.text, "html.parser")
        csrf_script = soup.find("script", {"id": "__NEXT_DATA__"})

        csrf_token, crvtoken = None, None

        # Extract CSRF token from JSON inside the script
        if csrf_script:
            csrf_data = json.loads(csrf_script.string)
            csrf_token = csrf_data["props"]["pageProps"]["data"]["csrf"]["token"]

        # Extract both hidden input values
        hidden_inputs = soup.find_all("input", {"aria-hidden": "true", "readonly": True})
        if len(hidden_inputs) >= 2:
            csrf_token = hidden_inputs[0]["value"]
            crvtoken = hidden_inputs[1]["value"]
        elif len(hidden_inputs) == 1:
            csrf_token = hidden_inputs[0]["value"]
            print(f"[{now()}] [Task {thread}] " + Fore.YELLOW + "⚠️ Only one hidden input found, CRV token might be missing!")

        if csrf_token and crvtoken:
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ CSRF Token: {csrf_token} | CRV Token: {crvtoken}")
            return csrf_token, crvtoken
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ Failed to extract CSRF or CRV token.")
            return None, None

    except requests.RequestException as e:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + f"❌ Error fetching tokens: {e}")
        return None, None

def login(thread, session, proxy, user_agent, email, password, cap_key, max_retries=3, timeout=10):
    """Perform login, handle CAPTCHA if encountered."""
    
    csrf_url = "https://login.bol.com/wsp/login"
    login_url = "https://login.bol.com/wsp/api/login"
    check_login_url = "https://www.bol.com/nl/rnwy/account/overzicht"

    # Step 1: Initialize session
    if not initialize_session(thread, session, proxy, timeout):
        print(f"[{now()}] [Task {thread}] ❌ Pre-request failed. Aborting login.")
        return False

    for attempt in range(1, max_retries + 1):
        try:
            # Step 2: Get CSRF & CRV Token
            csrf_token, crvtoken = get_login_tokens(thread, session, csrf_url, {}, proxy, timeout)
            if not csrf_token or not crvtoken:
                print(f"[{now()}] [Task {thread}] ⚠️ Retrying token fetch ({attempt}/{max_retries})...")
                time.sleep(2 ** attempt)
                continue  # Retry if token retrieval fails

            # Step 3: Build the login request
            json_data = {
                "j_username": email,
                "j_password": password,
                "_csrf": csrf_token,
                "crvtoken": crvtoken  
            }

            # Ensure all cookies are passed in the request
            cookie_header = "; ".join([f"{key}={value}" for key, value in session.cookies.items()])
            headers = {
                "User-Agent": user_agent,
                "Content-Type": "application/json",
                "Referer": csrf_url,
                "Origin": "https://login.bol.com",
                "x-csrf-token": csrf_token,
                "Cookie": cookie_header,
                "accept": "*/*",
                "accept-language": "nl-NL,nl;q=0.9,en-US;q=0.8,en;q=0.7",
                "sec-fetch-site": "same-origin",
                "sec-fetch-mode": "cors",
                "sec-fetch-dest": "empty",
                "priority": "u=1, i",
                "sec-ch-ua": '"Not A(Brand";v="8", "Chromium";v="132", "Google Chrome";v="132"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
            }

            # Step 4: Attempt Login
            response = session.post(login_url, json=json_data, headers=headers, proxies=proxy, timeout=timeout)

            # Check if CAPTCHA challenge is triggered
            if "captcha" in response.text.lower():
                print(response.text)
                print(f"[{now()}] [Task {thread}] ⚠️ CAPTCHA detected! Solving...")
                time.sleep(1000)

                # Solve CAPTCHA
                g_captcha_response = captcha(thread, proxy, cap_key, retries=3)
                if not g_captcha_response:
                    print(f"[{now()}] [Task {thread}] ❌ Failed to solve CAPTCHA.")
                    return False

                # Retry login with CAPTCHA response
                json_data["g-recaptcha-response"] = g_captcha_response
                response = session.post(login_url, json=json_data, headers=headers, proxies=proxy, timeout=timeout)

            # Step 5: Validate Login by Checking Redirected URL
            check_response = session.get(check_login_url, headers=headers, proxies=proxy, timeout=timeout, allow_redirects=True)

            if check_response.url == check_login_url:
                print(f"[{now()}] [Task {thread}] ✅ Login successful!")
                return session  # Return session for further actions
            else:
                print(f"[{now()}] [Task {thread}] ❌ Login failed. Redirected to: {check_response.url}")
                if attempt < max_retries:
                    print(f"[{now()}] [Task {thread}] 🔄 Retrying login attempt {attempt + 1}/{max_retries}...")
                    time.sleep(2 ** attempt)
                    continue  # Retry login
                else:
                    print(f"[{now()}] [Task {thread}] ❌ Max retries reached. Login failed.")
                    return False

        except requests.exceptions.RequestException as e:
            print(f"[{now()}] [Task {thread}] ❌ Request error: {e}")
            return False

    print(f"[{now()}] [Task {thread}] ❌ Max retries reached! Login failed.")
    return False
