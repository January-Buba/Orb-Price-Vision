"""Local comparison of prices entered by the player. No trade API."""
from statistics import median
import math
import re

UNITS={"div":"divine","chaos":"chaos","ex":"exalted","divine":"divine","exalted":"exalted"}


UNITS.update({"бож":"divine","див":"divine","хаос":"chaos","возв":"exalted","экз":"exalted"})


def compare(text,rates):
    prices=[]
    for part in text.split(";"):
        m=re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([a-zа-я]+)?\.?\s*",part.lower())
        if not m or (m[2] or "div") not in UNITS:
            raise ValueError("10 ex; 2 chaos; 0.1 div")
        unit=UNITS[m[2] or "div"]
        rate=1 if unit=="divine" else rates.get(unit)
        if not rate:
            raise ValueError("Нет курса / Missing rate: "+unit)
        amount=float(m[1].replace(",","."))/rate
        if not math.isfinite(amount) or not 0<amount<=1e9:
            raise ValueError("Цена вне диапазона / Invalid price")
        prices.append(amount)
    return median(prices), sorted(prices)[:5]
