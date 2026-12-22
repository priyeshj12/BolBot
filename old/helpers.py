"""Old code from February 2025, left as it was. It is not used by the bot and does not run on its own."""
import csv
import os
import random
import string
from datetime import datetime

from colorama import Fore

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

    print(f"[{now()}] [Task {thread}] " + Fore.GREEN + "Account saved to CSV!")
