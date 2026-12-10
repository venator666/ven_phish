"""WhatsApp number normalisation shared by order and spear flows."""
import re

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_wa(value: str) -> str:
    """Strip formatting, turn a leading 0 into the 62 country code, add '+'."""
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return "+" + digits


def valid_wa(value: str) -> bool:
    return bool(_E164.match(value or ""))
