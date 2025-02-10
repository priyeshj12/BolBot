import os
import json
import csv
import time
from flows import login_flow, suprise_flow, gen_flow
from settings import load_settings
from colorama import Fore, init

# Initialize Colorama with autoreset enabled
init(autoreset=True)

if __name__ == "__main__":
    os.system("clear")
    print("---------------------------------")
    print("Bol.com  | V1.0.0")
    print("---------------------------------")

    try:
        # Load settings and tasks
        settings = load_settings()
        
        with open('config/tasks.csv') as file:
            reader = csv.DictReader(file)
            login_tasks = list(reader)

        generator_tasks = json.loads(open("config/gen.json", "r").read())
        print(generator_tasks)

        thread_amount_login = len(login_tasks)
        thread_amount_generator = generator_tasks['tasks'][0]['quantity']
        print(thread_amount_generator)

        print("Loaded settings.json successfully")
        print(f"Loaded {thread_amount_login} login tasks successfully")
        print(f"Webhook: {settings['webHook']}")
        print(f"Delay: {settings['delay']}ms")
        print(f"ATC Delay: {settings['atcDelay']}ms")
        print("---------------------------------")

        # Release choice menu
        while True:
            try:
                print("1. Start safe tasks with created accounts")
                print("2. Start surprise tasks with created accounts")
                print("3. Start account generator")
                
                release_choice = int(input(time.strftime("[%H:%M:%S]") + " Please select: "))

                if release_choice == 1:
                    print("Starting tasks with created accounts")
                    login_flow(login_tasks, settings, thread_amount_login)
                    break
                elif release_choice == 2:
                    print("Starting tasks with surprise URL")
                    suprise_flow(login_tasks, settings, thread_amount_login)
                    break
                elif release_choice == 3:
                    print(f"Starting account generator with {thread_amount_generator} tasks")
                    gen_flow(generator_tasks, settings, thread_amount_generator)
                    break
                else:
                    print(Fore.RED + "That is not a valid option!")
            except Exception as error_message:
                print(Fore.RED + f"Invalid input: {error_message}")
    
    except Exception as e:
        print(f"Error: {e}")
