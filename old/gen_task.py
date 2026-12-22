"""Old code from February 2025, left as it was. It is not used by the bot and does not run on its own."""
import random
import time

import requests
from colorama import Fore
from helpers import get_random_string, now, save_generated_account
from modules.gen import register_account
from utils.proxy import get_proxy
from utils.user_agent import get_random_user_agent


def gen(thread, tasks, settings, max_retries=3):
    """
    Handles account generation process with retry logic and session management.
    Saves successful generations to a CSV file.
    """

    session = requests.Session()

    # Extract user information from tasks
    user_data = {
        "salutation": "MALE",  # Default value, modify if needed
        "first_name": tasks["tasks"][0]["first_name"],
        "infix": "",  # No infix provided, modify if necessary
        "last_name": tasks["tasks"][0]["last_name"],
        "street": tasks["tasks"][0]["street"],
        "house_number": tasks["tasks"][0]["house_number"],
        "postal_code": tasks["tasks"][0]["postal_code"],
        "city": tasks["tasks"][0]["city"],
        "country": "NL",  # Default country code for Netherlands
        "phone": "316" + "".join([str(random.randint(0, 9)) for _ in range(8)]),
        "birthdate": "",  # Modify if necessary
        "email": get_random_string() + tasks["tasks"][0]["catchall"],
        "password": tasks["tasks"][0]["password"],
    }

    print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"Using email: {user_data['email']}")

    # Get proxy and user agent
    user_agent = get_random_user_agent()
    proxy = get_proxy()

    # Retry logic for account generation
    for attempt in range(max_retries):
        print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"Attempting account generation ({attempt+1}/{max_retries})...")

        success = register_account(thread, session, user_data, proxy, settings['capmonsterKey'])  #Passing a dictionary instead
        if success:
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"Account generated successfully on attempt {attempt+1}.")

            # Save to CSV upon success
            user_data_filtered = {
            "email": user_data["email"],
            "password": user_data["password"],
            "first_name": user_data["first_name"],
            "last_name": user_data["last_name"],
            "street": user_data["street"],
            "house_number": user_data["house_number"],
            "postal_code": user_data["postal_code"],
            "city": user_data["city"],
            "telephone": user_data["phone"],
            }
            save_generated_account(thread, **user_data_filtered)
            return True  # Exit if successful

        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"Account generation failed on attempt {attempt+1}. Retrying...")
            time.sleep(2 ** attempt)  # Exponential backoff (2s, 4s, 8s)

    print(f"[{now()}] [Task {thread}] " + Fore.RED + "Account generation failed after maximum retries. Exiting...")
