"""Stash labels only from a chosen price, like the profiles of Exile UI."""
from overlay import label_specs
from price_sources import format_price

FLOORS=((1,"chaos"),(10,"chaos"),(1,"div"),(5,"div"))


def specs(slots,rates,choice):
    """Labels for choice 0 (every price) or 1..4 (a line of FLOORS, priced in its currency)."""
    if not choice:
        return label_specs(slots,rates)
    least,currency=FLOORS[choice-1]
    unit=1 if currency=="div" else rates.get("chaos",0)
    def text(total,rates):
        value=total*unit
        return format_price(total,rates) if currency=="div" else f"{value:.0f} chaos" if value>=10 else f"{value:.1f} chaos"
    return label_specs([s for s in slots if s.get("unit_value") is not None and round(s["total"]*unit,2)>=least],rates,price=text)
