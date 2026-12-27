"""Boss key guide. Data attribution in assets/Affixsmith-LICENSE.txt."""
import json
from functools import lru_cache
import lexicon


@lru_cache(maxsize=1)
def keys():
    rows=json.loads((lexicon.ASSETS/"bosses.json").read_text(encoding="utf8"))
    return {lexicon.fold(key):row for row in rows for key in row["keys"]}


def guide(name,prices,ru):
    row=keys().get(lexicon.fold(name))
    if not row:
        return ""
    from price_sources import format_price
    drops=sorted(((prices.lookup(d),d) for d in row["drops"]),key=lambda p:-(p[0] or 0))
    title=("Возможные награды" if ru else "Possible drops")+"  ·  "+row["from"]
    return "\n\n"+title+"\n"+"\n".join(
        "  •  "+(lexicon.display(d) if ru else d)+"   "+(format_price(v,prices.rates) if v else "—")
        for v,d in drops[:8])
