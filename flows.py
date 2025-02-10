import threading
import time
import re
from tasks import main_login, suprise, gen
from helpers import get_product_code

def login_flow(tasks, settings, thread_amount):
    for i in range(thread_amount):
        thread = threading.Thread(target=main_login, args=(i, tasks, settings))
        thread.start()
        time.sleep(0.1)

def suprise_flow(tasks, settings, thread_amount):
    url = input("Paste the Product URL for surprise mode\n")
    product_code = get_product_code(url)
    for i in range(thread_amount):
        thread = threading.Thread(target=suprise, args=(i, tasks, settings, url, product_code))
        thread.start()
        time.sleep(0.1)

def gen_flow(tasks, settings, thread_amount):
    print(thread_amount)
    for i in range(thread_amount):
        thread = threading.Thread(target=gen, args=(i, tasks, settings))
        thread.start()
        time.sleep(0.1)
