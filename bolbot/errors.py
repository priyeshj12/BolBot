"""Typed errors. Stages raise these instead of returning False."""

from typing import ClassVar


class BolBotError(Exception):
    """Base class for every error this project raises on purpose."""


class ConfigError(BolBotError):
    """A config or scenario file contains something that cannot be used."""


class InvalidTransition(BolBotError):
    """A task tried to move between two states that are not connected."""


class TaskStopped(BolBotError):
    """Raised inside a task thread when the user or the scenario stops it."""


class StageError(BolBotError):
    """Base class for everything that can go wrong inside a stage."""

    summary: ClassVar[str] = "stage failed"

    def __init__(self, detail: str = "") -> None:
        super().__init__(detail or self.summary)


class RetryableError(StageError):
    """The same stage may be tried again after a backoff delay."""


class RateLimited(RetryableError):
    summary = "429 too many requests"


class Forbidden(RetryableError):
    summary = "403 forbidden"


class ServerError(RetryableError):
    summary = "503 store unavailable"


class ProxyFailure(RetryableError):
    summary = "proxy did not respond"


class CaptchaFailed(RetryableError):
    summary = "captcha was not solved"


class CaptchaExpired(RetryableError):
    summary = "captcha token expired before use"


class CaptchaRequired(StageError):
    """The store wants a captcha token before it continues."""

    summary = "captcha required"


class BackToMonitor(StageError):
    """The product cannot be bought right now, so the task waits for the next restock."""


class SoldOut(BackToMonitor):
    summary = "sold out"


class PriceTooHigh(BackToMonitor):
    summary = "price is above the maximum"


class FatalError(StageError):
    """Trying again would not help."""


class LoginRejected(FatalError):
    summary = "the store rejected the login"


class PaymentDeclined(FatalError):
    summary = "the bank declined the payment"


class MonitorTimeout(FatalError):
    summary = "no stock before the monitor timeout"


class HandoffTimeout(FatalError):
    summary = "nobody finished the manual step in time"


class RetriesExhausted(FatalError):
    summary = "all attempts failed"
