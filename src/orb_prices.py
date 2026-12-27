"""Inline currency symbols for game prices, independent of dashboard abbreviations."""
from lexicon import ASSETS
import re
from PIL import Image, ImageTk


ORBS = {"div": "divine", "chaos": "chaos", "ex": "exalted"}
MARKS = {key: chr(0xe100+i) for i, key in enumerate(ORBS)}
SYMBOLS = {mark: key for key, mark in MARKS.items()}
SPLIT = re.compile("(["+"".join(SYMBOLS)+"])")
PRICE = re.compile(r"(?<=\d )(div|chaos|ex)\b")


def game_text(app, text):
    if app.cfg.get("price_style")=="both":
        text=PRICE.sub(lambda m: MARKS[m[0]]+" "+m[0],text)
    elif app.cfg.get("currency_icons") or app.cfg.get("price_style")=="icon":
        text = PRICE.sub(lambda m: MARKS[m[0]], text)
    return app.local(text)


def orb(canvas, key, size):
    if not hasattr(canvas, "_orbs"):
        canvas._orbs = {}
    cache = canvas._orbs
    if (key, size) not in cache:
        try:
            with Image.open(ASSETS / (ORBS[key]+"-orb.webp")) as im:
                image = im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                cache[key, size] = ImageTk.PhotoImage(image, master=canvas)
        except OSError:
            cache[key, size] = None
    return cache[key, size]


def price_text(c, x, y, *, text, font, anchor, fill, tags=()):
    """Return one movable canvas id/tag for the whole line, including both totals."""
    if not SPLIT.search(text):
        return c.create_text(x, y, text=text, font=font, anchor=anchor, fill=fill, tags=tags)
    from tkinter import font as tkfont
    if not hasattr(c, "_line_sizes"):
        c._line_sizes = {}
    if font not in c._line_sizes:
        c._line_sizes[font] = tkfont.Font(root=c, font=font).metrics("linespace")
    height = c._line_sizes[font]
    group = None
    cursor = 0
    for part in SPLIT.split(text):
        if not part:
            continue
        key = SYMBOLS.get(part)
        image = orb(c, key, height) if key else None
        if image:
            item = c.create_image(cursor, 0, image=image, anchor="w", tags=tags)
        else:
            item = c.create_text(cursor, 0, text=key or part, font=font,
                                 anchor="w", fill=fill, tags=tags)
        group = group or f"price{item}"
        c.addtag_withtag(group, item)
        cursor = c.bbox(item)[2]
    l, t, r, b = c.bbox(group)
    ax = l if "w" in anchor else r if anchor in ("e","se") else (l+r)/2
    ay = b if anchor.startswith("s") else t if anchor.startswith("n") else (t+b)/2
    c.move(group, x-ax, y-ay)
    return group
