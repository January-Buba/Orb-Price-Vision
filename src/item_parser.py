"""Parser for Path of Exile 2 clipboard item text (Ctrl+C on an item in game).

The game copies items in a stable, sectioned format separated by lines of
'--------'. Example (rare):

    Item Class: Bows
    Rarity: Rare
    Doom Song
    Gemini Bow
    --------
    Physical Damage: 45-89
    Critical Hit Chance: 5.00%
    Attacks per Second: 1.20
    --------
    Requirements:
    Level: 62
    Dex: 170
    --------
    Item Level: 75
    --------
    +35% to Fire Resistance
    ...

This module turns that text into a small dataclass the rest of the app uses.
It never talks to the game process; it only reads text the user copied.
"""
from __future__ import annotations

import re
import lexicon
from dataclasses import dataclass, field

SECTION_SEP = "--------"

# Lines that are item properties / requirements, not searchable mods.
_PROPERTY_PREFIXES = (
    "item class:", "rarity:", "quality:", "item level:", "level:",
    "str:", "dex:", "int:", "requirements:", "sockets:", "stack size:",
    "physical damage:", "elemental damage:", "chaos damage:",
    "critical hit chance:", "attacks per second:", "armour:", "evasion rating:",
    "energy shield:", "block chance:", "spirit:", "reload time:",
    "charm slots:", "grants skill:", "requires:", "radius:", "limited to:",
    "note:", "price:", "talisman tier:", "map tier:", "waystone tier:",
    "revives available:", "monster pack size:", "item rarity:",
    "item quantity:", "magic monsters:", "rare monsters:",
)

_FLAG_LINES = {"corrupted", "mirrored", "unidentified", "fractured item",
               "synthesised item", "split"}


@dataclass
class ParsedItem:
    raw: str
    item_class: str = ""
    rarity: str = ""            # Normal / Magic / Rare / Unique / Currency / Gem
    name: str = ""               # unique name, or rare generated name
    base_type: str = ""          # e.g. "Gemini Bow"; for currency = the name
    item_level: int | None = None
    quality: int | None = None
    sockets: str = ""
    stack_size: int | None = None
    corrupted: bool = False
    unidentified: bool = False
    implicit_mods: list[str] = field(default_factory=list)
    explicit_mods: list[str] = field(default_factory=list)
    enchant_mods: list[str] = field(default_factory=list)

    gem_level: int | None = None
    listing_seller: int | None = None  # anonymous number within one page
    from_listing: bool = False

    @property
    def market_name(self):
        if self.gem_level:
            return f"{self.base_type} (Level {self.gem_level})"
        return self.name if self.rarity=="Unique" else self.base_type

    @property
    def display_name(self) -> str:
        if self.gem_level:
            return self.market_name
        if self.rarity == "Unique" and self.name:
            return self.name
        if self.name and self.base_type and self.name != self.base_type:
            return f"{self.name} ({self.base_type})"
        return self.base_type or self.name or "Unknown item"

    @property
    def is_stackable(self) -> bool:
        return self.rarity in ("Currency", "Gem") or self.stack_size is not None


def _clean_mod(line: str) -> str:
    """Strip trailing annotations like ' (implicit)', ' (fractured)', ranges."""
    line = re.sub(r"\s*\((implicit|enchant|fractured|crafted|desecrated|rune|собственное|зачарование|расколотое|руна|создано|осквернённое|оскверненное)\)\s*$",
                  "", line, flags=re.I)
    # Advanced mod descriptions add roll ranges in parentheses: "+35(30-40)% ..."
    line = re.sub(r"(\d)\(\d+(?:[.,]\d+)?-\d+(?:[.,]\d+)?\)", r"\1", line)
    return line.strip()


def parse_item(text: str) -> ParsedItem | None:
    """Parse clipboard text. Returns None if it doesn't look like an item."""
    if not isinstance(text,str) or len(text)>65536:
        return None
    original=text
    text=lexicon.normalize_clipboard(text)
    if not text or "Item Class:" not in text:
        return None
    item = ParsedItem(raw=original)
    sections = [s.strip("\n") for s in text.replace("\r\n", "\n").split(SECTION_SEP)]
    sections = [s for s in sections if s.strip()]
    if not sections:
        return None

    # --- Header section: class / rarity / name / base ---
    header_lines = [ln.strip() for ln in sections[0].splitlines() if ln.strip()]
    name_lines: list[str] = []
    for ln in header_lines:
        low = ln.lower()
        if low.startswith("item class:"):
            item.item_class = ln.split(":", 1)[1].strip()
        elif low.startswith("rarity:"):
            item.rarity = ln.split(":", 1)[1].strip()
        else:
            name_lines.append(ln)
    if item.rarity=="Normal" and lexicon.fold(item.item_class) in {
            "skill gems","support gems","spirit gems","камни умений","камни поддержки","камни духа"}:
        item.rarity="Gem"
    if item.rarity in ("Rare", "Unique") and len(name_lines) >= 2:
        item.name, item.base_type = name_lines[0], name_lines[1]
    elif name_lines:
        # Magic items embed affixes in the name; keep whole line as base guess,
        # trade search will fall back gracefully. Currency/gems: name == base.
        item.name = item.base_type = name_lines[0]

    if item.rarity=="Unique" and len(name_lines)==1 and "Unidentified" in sections[1:]:
        item.name=item.base_type=lexicon.canonical(item.base_type)
    elif item.rarity=="Unique" and len(name_lines)>=2:
        item.name=lexicon.canonical(item.name,"UNIQUE")
        item.base_type=lexicon.canonical(item.base_type)
    elif item.rarity=="Rare":
        item.base_type=lexicon.canonical(item.base_type)
    elif item.rarity!="Magic":
        item.name=item.base_type=lexicon.canonical(item.base_type,"GEM" if item.rarity=="Gem" else "ITEM")
        if item.rarity=="Gem":
            item.name=item.base_type=lexicon.canonical(item.base_type)
        level=re.search(r"(?m)^Level:\s*(\d{1,2})\b",text)
        if level and (item.rarity=="Gem" or item.name in ("Uncut Skill Gem","Uncut Support Gem","Uncut Spirit Gem")):
            item.gem_level=int(level[1])

    # --- Remaining sections ---
    # Heuristic: the section containing "Item Level:" splits properties (above)
    # from mods (below). Implicits are the first mod section when the item has
    # more than one mod section; enchants are tagged '(enchant)'.
    mod_sections: list[list[str]] = []
    seen_item_level = False
    for section in sections[1:]:
        lines = [ln.strip() for ln in section.splitlines() if ln.strip()]
        section_mods: list[str] = []
        for ln in lines:
            low = ln.lower()
            if low.startswith("item level:"):
                seen_item_level = True
                m = re.search(r"\d+", ln)
                item.item_level = int(m.group()) if m else None
            elif low.startswith("quality:"):
                m = re.search(r"\+?(\d+)", ln)
                item.quality = int(m.group(1)) if m else None
            elif low.startswith("sockets:"):
                item.sockets = ln.split(":", 1)[1].strip()
            elif low.startswith("stack size:"):
                m = re.fullmatch(r"stack size:\s*(\d{1,9})\s*/\s*\d{1,9}",low)
                if not m:
                    return None
                item.stack_size = int(m.group(1)) if m else None
            elif low in _FLAG_LINES:
                if low == "corrupted":
                    item.corrupted = True
                if low == "unidentified":
                    item.unidentified = True
            elif low.startswith(_PROPERTY_PREFIXES):
                continue
            elif low.startswith(("flavour text", '"')) or ln.startswith('"'):
                continue  # flavour text
            elif seen_item_level or item.rarity in ("Currency", "Gem"):
                section_mods.append(ln)
            # Lines before Item Level that aren't properties are usually
            # weapon/armour stats already filtered above; ignore the rest.
        if section_mods:
            mod_sections.append(section_mods)

    # Split mod sections into implicit / explicit. Enchant-tagged lines are
    # pulled out wherever they appear.
    cleaned_sections: list[list[str]] = []
    for section in mod_sections:
        cleaned = []
        for ln in section:
            if ln.lower().endswith(("(enchant)", "(зачарование)")):
                item.enchant_mods.append(_clean_mod(ln))
            else:
                cleaned.append(_clean_mod(ln))
        if cleaned:
            cleaned_sections.append(cleaned)
    if len(cleaned_sections) >= 2:
        item.implicit_mods = cleaned_sections[0]
        for s in cleaned_sections[1:]:
            item.explicit_mods.extend(s)
    elif cleaned_sections:
        item.explicit_mods = cleaned_sections[0]

    if not item.item_class or not item.rarity or not item.name or item.stack_size == 0:
        return None
    return item
