"""LOGIN: warm up the session, collect the tokens and sign in."""

from dataclasses import dataclass

from bolbot.errors import CaptchaRequired
from bolbot.stages.base import TaskContext


@dataclass(frozen=True, slots=True)
class LoginResult:
    email: str
    needed_captcha: bool


def log_in(ctx: TaskContext) -> LoginResult:
    store, session, account = ctx.store, ctx.session, ctx.task.account
    store.warm_up(session)
    tokens = store.fetch_login_tokens(session)
    captcha = ctx.usable_captcha()
    try:
        store.log_in(session, account, tokens, captcha)
    except CaptchaRequired:
        captcha = ctx.solve_captcha("login")
        store.log_in(session, account, tokens, captcha)
    ctx.use_captcha()
    store.verify_login(session)
    ctx.note(f"logged in as {account.email}")
    return LoginResult(account.email, needed_captcha=captcha is not None)
