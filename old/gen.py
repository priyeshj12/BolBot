"""Old code from February 2025, left as it was. It is not used by the bot and does not run on its own."""
import requests
from bs4 import BeautifulSoup
import time
from colorama import Fore
from helpers import solve_captcha


REGISTER_URL = "https://www.bol.com/nl/account/registreren"
REGISTER_SUBMIT_URL = "https://www.bol.com/nl/account/registreren"

def get_registration_tokens(thread, session, proxy):
    """
    Fetches CSRF and other hidden tokens required for registration from the Bol.com register page.

    Args:
        session (requests.Session): Active session to maintain cookies.
        proxy (dict): Optional proxy settings.

    Returns:
        dict: Tokens needed for registration.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Referer": "https://www.bol.com/nl/account/registreren",
    }

    try:
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread}] " + Fore.BLUE + "Fetching registration page tokens...")
        response = session.get(REGISTER_URL, headers=headers, proxies=proxy)

        if response.status_code != 200:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread}] " + Fore.RED + f"Failed to load registration page (Status: {response.status_code})")
            return None

        soup = BeautifulSoup(response.text, "html.parser")
        # Extract CSRF token
        csrf_token_input = soup.find("input", {"name": "csrf_token"})
        csrf_token = csrf_token_input["value"] if csrf_token_input else None

        # Extract XSRF token from cookies
        xsrf_token = session.cookies.get("XSRF-TOKEN", None)

        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread}] " + Fore.GREEN + f"Extracted CSRF Token: {csrf_token}")
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread}] " + Fore.GREEN + f"Extracted XSRF Token: {xsrf_token}")

        return {
            "csrf_token": csrf_token,
            "xsrf_token": xsrf_token,
        }

    except requests.RequestException as e:
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread}] " + Fore.RED + f"Error fetching registration page: {e}")
        return None


def register_account(thread_id, session, user_data, random_proxy, capmonster_key, retries=3):
    """
    Attempts account registration. If CAPTCHA is required, it retries with solved CAPTCHA.

    Args:
        thread_id (int): Unique thread identifier.
        session (requests.Session): Active session with cookies.
        user_data (dict): User registration details.
        random_proxy (str): Proxy string in the format "host:port:user:pass".
        capmonster_key (str): CapMonster API key.
        retries (int): Number of retries before failing.

    Returns:
        bool: True if successful, False otherwise.
    """

    for attempt in range(1, retries + 1):
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.BLUE + f"Attempt {attempt}/{retries}: Fetching registration tokens...")

        # Fetch required tokens
        tokens = get_registration_tokens(thread_id, session, random_proxy)
        if not tokens:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "Failed to fetch required tokens for registration.")
            return False

        headers = {
            "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            "Origin": "https://www.bol.com",
            "Referer": "https://www.bol.com/nl/account/registreren",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
            "X-XSRF-TOKEN": tokens["xsrf_token"],
        }

        data = {
            "salutation": user_data["salutation"],
            "firstName": user_data["first_name"],
            "infix": user_data["infix"],
            "lastName": user_data["last_name"],
            "postalCode": user_data["postal_code"],
            "houseNumber": user_data["house_number"],
            "streetName": user_data["street"],
            "city": user_data["city"],
            "countryCode": user_data["country"],
            "phoneNumber": user_data["phone"],
            "birthdate": user_data["birthdate"],
            "email": user_data["email"],
            "password": user_data["password"],
        }

                # First attempt: **Without CAPTCHA**
        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.BLUE + "Sending registration request (without CAPTCHA)...")
        response = session.post(REGISTER_SUBMIT_URL, headers=headers, data=data, proxies=random_proxy)

        try:
            response_json = response.json()  # Parse JSON response
        except ValueError:
            response_json = {}

        # If registration succeeds without CAPTCHA
        if response.status_code == 200:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + "Account registered successfully!")
            return True

        # Check if CAPTCHA is required
        captcha_required = response_json.get("captchaRequired", False)

        if captcha_required:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.YELLOW + "CAPTCHA detected! Solving...")

            # Re-get the tokens before retrying
            tokens = get_registration_tokens(thread_id, session, random_proxy)
            headers['X-XSRF-TOKEN'] = tokens['xsrf_token']

            captcha_token = solve_captcha(thread_id, random_proxy, capmonster_key, REGISTER_SUBMIT_URL, '6LfvbwkTAAAAANOIO8BXcuW1TzqOPfdZ3aUPhuPY')

            if not captcha_token:
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "CAPTCHA solving failed. Retrying registration...")
                continue  # Retry solving CAPTCHA

            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + "CAPTCHA solved! Retrying registration with CAPTCHA...")

            # Add CAPTCHA token to data
            data["g-recaptcha-response"] = captcha_token

            # Retry registration with CAPTCHA token
            response = session.post(REGISTER_SUBMIT_URL, headers=headers, data=data, proxies=random_proxy)
            try:
                response_json = response.json()  # Parse JSON again
            except ValueError:
                response_json = {}

            if response.status_code == 200:
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.GREEN + "Account registered successfully!")
                return True
            else:
                print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"Registration failed after solving CAPTCHA. Status: {response.status_code}, Response: {response.text}")

        else:
            print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + f"Registration failed without CAPTCHA. Status: {response.status_code}, Response: {response.text}")

        print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.YELLOW + f"Retrying registration... ({attempt}/{retries})")

    print(f"[{time.strftime('%H:%M:%S')}] [Task {thread_id}] " + Fore.RED + "Failed to register after all retries.")
    return False
