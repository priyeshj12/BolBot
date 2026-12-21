class ConfigError(Exception):
    """Something is wrong in the config or scenarios folder."""


class SiteError(Exception):
    """A request failed. Trying again can help."""


class ProxyError(SiteError):
    """The proxy did not respond. Try again with another one."""


class CaptchaAsked(Exception):
    """The shop wants a captcha first."""


class SoldOut(Exception):
    """Back to waiting for a restock."""


class GiveUp(Exception):
    """Trying again does not help."""
