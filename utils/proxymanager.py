import random

class ProxyManager:
    def __init__(self, proxy_file):
        self.proxy_file = proxy_file
        self.proxies = self.load_proxies()

    def load_proxies(self):
        """Load proxies from a file, expecting one proxy per line in host:port:user:pass format."""
        try:
            with open(self.proxy_file, "r") as file:
                proxies = [line.strip() for line in file.readlines() if line.strip()]
            if not proxies:
                raise ValueError("Proxy list is empty.")
            return proxies
        except FileNotFoundError:
            raise FileNotFoundError(f"Proxy file '{self.proxy_file}' not found.")

    def random_proxy(self):
        """Return a random proxy from the list."""
        if not self.proxies:
            raise ValueError("No proxies available.")
        proxy = random.choice(self.proxies)
        return Proxy(proxy)

class Proxy:
    def __init__(self, proxy_str):
        """Initialize Proxy object from a string in host:port:user:pass format."""
        self.proxy_str = proxy_str
        self.proxy_dict = self.parse_proxy()

    def parse_proxy(self):
        """Parse the proxy string into a usable dictionary format for requests."""
        try:
            host, port, user, password = self.proxy_str.split(":")
            return {
                "http": f"http://{user}:{password}@{host}:{port}",
                "https": f"https://{user}:{password}@{host}:{port}",
            }
        except ValueError:
            raise ValueError(f"Invalid proxy format: {self.proxy_str}. Expected format: host:port:user:pass")

    def get_dict(self):
        """Return the proxy dictionary format for requests."""
        return self.proxy_dict
