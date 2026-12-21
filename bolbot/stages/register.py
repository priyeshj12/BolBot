"""REGISTER: create a simulated account, with a captcha when the store asks for one."""

import string
from random import Random

from bolbot.errors import CaptchaRequired
from bolbot.events import AccountCreated
from bolbot.models import Account
from bolbot.stages.base import TaskContext
from bolbot.store import NewAccount


def register_account(ctx: TaskContext, account: Account) -> AccountCreated:
    store, session = ctx.store, ctx.session
    template = ctx.generator
    new = NewAccount(account=account, template=template, phone=fake_phone(session.rng))
    token = store.fetch_registration_token(session)
    captcha = ctx.usable_captcha()
    try:
        store.register(session, new, token, captcha)
    except CaptchaRequired:
        captcha = ctx.solve_captcha("registration")
        token = store.fetch_registration_token(session)
        store.register(session, new, token, captcha)
    ctx.use_captcha()
    return AccountCreated(
        at=ctx.now,
        task_id=ctx.task.id,
        email=account.email,
        password=str(account.password),
        first_name=template.first_name,
        last_name=template.last_name,
        street=template.street,
        house_number=template.house_number,
        postal_code=template.postal_code,
        city=template.city,
        phone=new.phone,
    )


def random_local_part(rng: Random) -> str:
    """Return 6 to 17 random letters and digits, with a new length on every call."""
    alphabet = string.ascii_letters + string.digits
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(6, 17)))


def fake_phone(rng: Random) -> str:
    """Return a number in the original format that cannot belong to anyone."""
    return f"31600000{rng.randrange(1000):03d}"
