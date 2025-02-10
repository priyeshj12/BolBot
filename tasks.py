import requests
import time, random
from modules.authentication import login
from modules.cart import clear_cart
from modules.checkout import add_to_cart
from modules.payment import payment
from modules.gen import register_account
from utils.proxy import get_proxy
from utils.user_agent import get_random_user_agent
from helpers import now, send_discord_embed, get_product_code, get_random_string, save_generated_account
from colorama import Fore

def main_login(thread, tasks, settings, max_retries=3):
    """Handles the login and automation process, ensuring login succeeds before proceeding."""
    session = requests.Session()
    email = tasks[thread]['EMAIL']
    password = tasks[thread]['PASSWORD']
    url = tasks[thread]['URL']
    bank = tasks[thread]['BANK']
    quantity = tasks[thread]['QUANTITY']
    afterpay = tasks[thread]['AFTERPAY']
    product_code = get_product_code(url)
    
    user_agent = get_random_user_agent()
    proxy = get_proxy()
    print(f"[{thread}] Using Proxy:", proxy)

    # **Retry Login Logic**
    for attempt in range(max_retries):
        login_success = login(thread, session, proxy, user_agent, email, password, settings['capmonsterKey'])
        
        if login_success:
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ Login successful on attempt {attempt + 1}.")
            break  # Exit retry loop if login works
        else:
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Login failed on attempt {attempt + 1}. Retrying...")
            time.sleep(2 ** attempt)  # Exponential backoff (2s, 4s, 8s)

    # **Abort if all login attempts fail**
    if not login_success:
        print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ Login failed after maximum retries. Exiting...")
        return False  # Stop script execution

    while True:
        payment_var = False
        clear_cart(thread, session, proxy)
        start_time = time.time()
        add_to_cart(thread, session, proxy, user_agent, url, quantity, product_code)
        
        
        ordernumber, PAYMENT_URL, price = payment(thread, session, proxy, user_agent, start_time, email, url, settings['webHook'], bank, afterpay, password)
        send_discord_embed(ordernumber, product_code, PAYMENT_URL, price, quantity, email, url, mode="Normal", webhook=settings['webHook'])
        payment_var = True
        if payment_var == True:
            break
        else:
            print(f'[{now()}] [Task {thread}]' + Fore.RED + ' - Payment unsuccessful')
            print(f'[{now()}] [Task {thread}]' + Fore.BLACK + ' - Retrying ATC')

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

    print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"📧 Using email: {user_data['email']}")

    # Get proxy and user agent
    user_agent = get_random_user_agent()
    proxy = get_proxy()

    # Retry logic for account generation
    for attempt in range(max_retries):
        print(f"[{now()}] [Task {thread}] " + Fore.BLUE + f"🔄 Attempting account generation ({attempt+1}/{max_retries})...")

        success = register_account(thread, session, user_data, proxy, settings['capmonsterKey'])  #✅ Passing a dictionary instead
        if success:
            print(f"[{now()}] [Task {thread}] " + Fore.GREEN + f"✅ Account generated successfully on attempt {attempt+1}.")
            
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
            print(f"[{now()}] [Task {thread}] " + Fore.RED + f"⚠️ Account generation failed on attempt {attempt+1}. Retrying...")
            time.sleep(2 ** attempt)  # Exponential backoff (2s, 4s, 8s)

    print(f"[{now()}] [Task {thread}] " + Fore.RED + "❌ Account generation failed after maximum retries. Exiting...")
    
    
def suprise(thread, tasks, settings, url, product_code, max_retries=5):
    """Handles the login and automation process, ensuring login succeeds before proceeding."""
    session = requests.Session()
    email = tasks[thread]['EMAIL']
    password = tasks[thread]['PASSWORD']
    bank = tasks[thread]['BANK']
    quantity = tasks[thread]['QUANTITY']
    afterpay = tasks[thread]['AFTERPAY']
    
    user_agent = get_random_user_agent()
    proxy = get_proxy()

    # **Retry Login Logic**
    for attempt in range(max_retries):
        login_success = login(thread, session, proxy, user_agent, email, password, settings['2capkey'])
        
        if login_success:
            print(f"[{now()}] " + Fore.GREEN + f"✅ Login successful on attempt {attempt + 1}.")
            break  # Exit retry loop if login works
        else:
            print(f"[{now()}] " + Fore.RED + f"⚠️ Login failed on attempt {attempt + 1}. Retrying...")
            time.sleep(2 ** attempt)  # Exponential backoff (2s, 4s, 8s)

    # **Abort if all login attempts fail**
    if not login_success:
        print(f"[{now()}] " + Fore.RED + "❌ Login failed after maximum retries. Exiting...")
        return False  # Stop script execution

    while True:
        payment_var = False
        clear_cart(thread, session, proxy)
        start_time = time.time()
        add_to_cart(thread, session, proxy, user_agent, url, quantity, product_code)
        
        
        ordernumber, PAYMENT_URL, price = payment(thread, session, proxy, user_agent, start_time, email, url, settings['webHook'], bank, afterpay, password)
        send_discord_embed(ordernumber, product_code, PAYMENT_URL, price, quantity, email, url, mode="Surprise", webhook=settings['webHook'])
        payment_var = True
        if payment_var == True:
            break
        else:
            print(f'[{now()}] [Task {thread}]' + Fore.RED + ' - Payment unsuccessful')
            print(f'[{now()}] [Task {thread}]' + Fore.BLACK + ' - Retrying ATC')