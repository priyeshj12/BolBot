from utils.proxymanager import ProxyManager

def get_proxy():
    proxy_manager = ProxyManager('config/proxylist.txt')
    return proxy_manager.random_proxy().get_dict()