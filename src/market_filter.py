"""Local filters for the poe.ninja snapshot. All stored amounts are in divines."""
from functools import lru_cache
import math
import re
import lexicon


@lru_cache(maxsize=8192)
def search_text(name):
    return lexicon.fold(name+" "+lexicon.display(name))


def bounds(low,high,unit,rates):
    def parse(raw):
        raw=raw.strip().replace(",",".")
        if not raw:
            return None
        if not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)",raw) or not math.isfinite(float(raw)):
            raise ValueError("number")
        return float(raw)
    lo,hi=parse(low),parse(high)
    if lo is None and hi is None:
        return None,None
    if lo is not None and hi is not None and lo>hi:
        raise ValueError("order")
    factor=1 if unit=="divine" else rates.get(unit)
    if not factor or factor<=0 or not math.isfinite(factor):
        raise ValueError("rate")
    return tuple(value/factor if value is not None else None for value in (lo,hi))


def select(categories,query,category,stars,only_stars,limits):
    lo,hi=limits
    words=lexicon.fold(query).split()
    for group,items in categories.items():
        if category not in ("∗",group):
            continue
        for name,value in items:
            if only_stars and name not in stars:
                continue
            if lo is not None and value<lo and not math.isclose(value,lo,rel_tol=1e-12):
                continue
            if hi is not None and value>hi and not math.isclose(value,hi,rel_tol=1e-12):
                continue
            if words:
                text=search_text(name)
                if not all(word in text for word in words):
                    continue
            yield name,group,value
