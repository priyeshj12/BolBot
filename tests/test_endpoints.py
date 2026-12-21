"""The historical URLs must stay exactly as they were."""

from bolbot import endpoints

SHOP_AND_CAPTCHA_URLS = """\
https://www.bol.com
https://www.bol.com/
https://www.bol.com/nl/nl/
https://login.bol.com
https://login.bol.com/wsp/login
https://login.bol.com/wsp/api/login
https://www.bol.com/nl/rnwy/account/overzicht
https://www.bol.com/nl/nl/basket/
https://www.bol.com/nl/rnwy/basket/v1/items/
https://www.bol.com/nl/nl/prijsoverzicht/A/{product_code}
https://www.bol.com/nl/order/basket/addItems.html
https://www.bol.com/nl/account/registreren
https://www.bol.com/nl/rnwy/checkout
https://www.bol.com/nl/nl/rnwy/checkout
https://www.bol.com/nl/rnwy/v2/checkout/payments/plans/update-method
https://www.bol.com/nl/rnwy/checkout/command/execute-payment-plan
https://www.bol.com/nl/payment-execution/
https://api.capmonster.cloud/createTask
https://api.capmonster.cloud/getTaskResult
""".splitlines()

DISCORD_IMAGES = [
    "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Bol.com_logo.svg/1200px-Bol.com_logo.svg.png",
    "https://cdn.discordapp.com/emojis/728240001418133505.webp?",
]


def test_endpoints_match_the_historical_list_character_by_character() -> None:
    constants = [
        value
        for name, value in vars(endpoints).items()
        if name.isupper() and isinstance(value, str)
    ]
    assert len(SHOP_AND_CAPTCHA_URLS) == 19
    assert sorted(constants) == sorted(SHOP_AND_CAPTCHA_URLS + DISCORD_IMAGES)
