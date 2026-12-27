"""Which prices are worth a label: the player's own limits for the stash and Ritual."""
from overlay import label_specs
from price_sources import format_price

CURRENCIES=("chaos","ex","div")
FLOORS=[[1,"chaos"],[10,"chaos"],[1,"div"],[5,"div"]]


def per_divine(currency,rates):
    return 1 if currency=="div" else rates.get({"ex":"exalted"}.get(currency,currency),0)


def over(slots,limit,rates):
    """Slots worth at least limit, [amount, currency]; amount 0 lets everything through."""
    least,currency=limit
    if not least:
        return slots
    unit=per_divine(currency,rates)
    import strategy
    values=[s["total"]*unit if s.get("unit_value") is not None else None for s in slots]
    return [slots[i] for i in strategy.execute("floor",dict(values=values,min=least))]


def specs(slots,rates,changes,cfg):
    """Labels of the stash and frames around the dear items, by the buttons under the stash."""
    if cfg["stash_per_unit"]:
        slots=[{**s,"total":s["unit_value"]} for s in slots if s.get("unit_value") is not None]
    choice=cfg["stash_floor"]
    limit=cfg["stash_floors"][choice-1] if choice else [0,"div"]
    slots=over(slots,limit,rates)
    def text(slot):
        # A chosen price also chooses the currency of the labels, as in Exile UI.
        value=slot["total"]*per_divine(limit[1],rates)
        if not choice or limit[1]=="div" and value>=1:
            price=format_price(slot["total"],rates)
        else:
            price=(f"{value:.2f}".rstrip("0").rstrip(".") if limit[1]=="div" else f"{value:.0f}" if value>=10 else f"{value:.1f}")+" "+limit[1]
        change=changes.get(str(slot.get("name")).lower(),0)
        if cfg["trend_from"] and abs(change)>=cfg["trend_from"]:
            price+=" ▲" if change>0 else " ▼"
        return price
    frames=[s["rect"] for s in over(slots,cfg["stash_glow"],rates) if s.get("rect")] if cfg["stash_glow"][0] else []
    return label_specs(slots,rates,price=text),frames
