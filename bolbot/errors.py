class ConfigError(Exception):
    """Something is wrong in the config folder."""


class SiteError(Exception):
    """A request failed. Trying again can help."""


class ProxyError(SiteError):
    """The proxy did not respond. Try again with another one."""


class SoldOut(Exception):
    """Can not buy it now. Back to waiting for stock."""


class GiveUp(Exception):
    """Trying again does not help."""
