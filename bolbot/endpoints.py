"""The URLs the bot was made for. They are old, not maintained and kept exactly as they were."""

from typing import Final

# Only used in the Origin and Referer headers.
SHOP_ORIGIN: Final = "https://www.bol.com"
SHOP_REFERER: Final = "https://www.bol.com/"
LOGIN_ORIGIN: Final = "https://login.bol.com"
CHECKOUT_REFERER: Final = "https://www.bol.com/nl/nl/rnwy/checkout"

# Session and login.
HOME: Final = "https://www.bol.com/nl/nl/"
LOGIN_PAGE: Final = "https://login.bol.com/wsp/login"
LOGIN_API: Final = "https://login.bol.com/wsp/api/login"
ACCOUNT_OVERVIEW: Final = "https://www.bol.com/nl/rnwy/account/overzicht"

# Basket and offers.
BASKET: Final = "https://www.bol.com/nl/nl/basket/"
BASKET_ITEMS: Final = "https://www.bol.com/nl/rnwy/basket/v1/items/"
OFFERS: Final = "https://www.bol.com/nl/nl/prijsoverzicht/A/{product_code}"
ADD_TO_BASKET: Final = "https://www.bol.com/nl/order/basket/addItems.html"

# Checkout and payment.
CHECKOUT: Final = "https://www.bol.com/nl/rnwy/checkout"
UPDATE_PAYMENT_METHOD: Final = (
    "https://www.bol.com/nl/rnwy/v2/checkout/payments/plans/update-method"
)
EXECUTE_PAYMENT_PLAN: Final = (
    "https://www.bol.com/nl/rnwy/checkout/command/execute-payment-plan"
)
PAYMENT_EXECUTION: Final = "https://www.bol.com/nl/payment-execution/"

# Account registration. Only used by the code in the old folder.
REGISTER: Final = "https://www.bol.com/nl/account/registreren"

# Captcha service. Only used by the code in the old folder.
CAPTCHA_CREATE_TASK: Final = "https://api.capmonster.cloud/createTask"
CAPTCHA_GET_RESULT: Final = "https://api.capmonster.cloud/getTaskResult"

# Images in the Discord webhook.
DISCORD_AVATAR_IMAGE: Final = "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Bol.com_logo.svg/1200px-Bol.com_logo.svg.png"
DISCORD_FOOTER_IMAGE: Final = (
    "https://cdn.discordapp.com/emojis/728240001418133505.webp?"
)
