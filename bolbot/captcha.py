"""Simulated captchas. Nothing gets solved here, a task just waits and gets a fake token."""
from collections import namedtuple

from bolbot import endpoints
from bolbot.console import BAD, BUSY, GOOD
from bolbot.errors import SiteError

TOKEN_SECONDS = 120

Token = namedtuple("Token", "value expires")


class CaptchaQueue:
    def __init__(self, clock, log, slots, fail_chance):
        self.clock = clock
        self.log = log
        self.free = slots
        self.fail_chance = fail_chance
        self.queue = []

    def solve(self, name, rng):
        while not self.free:
            self.log(name, f"Waiting for a captcha slot ({len(self.queue) + 1} in queue)", BUSY)
            self.clock.wait_in(self.queue)
        self.free -= 1
        try:
            self.log(name, "Getting captcha response", BUSY)
            self.log.request(name, "POST", endpoints.CAPTCHA_CREATE_TASK, 200)
            self.clock.sleep(rng.uniform(3, 9))
            self.log.request(name, "POST", endpoints.CAPTCHA_GET_RESULT, 200)
        finally:
            self.free += 1
            self.clock.wake(self.queue, 1)
        if rng.random() < self.fail_chance:
            self.log(name, "Captcha could not be solved", BAD)
            raise SiteError("Captcha failed")
        self.log(name, f"Got fake captcha token, valid for {TOKEN_SECONDS} seconds", GOOD)
        return Token(f"fake-token-{rng.getrandbits(32):08x}", self.clock.now + TOKEN_SECONDS)

    def is_valid(self, token):
        return token is not None and token.expires > self.clock.now
