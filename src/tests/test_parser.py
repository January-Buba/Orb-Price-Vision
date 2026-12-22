"""Parser unit tests with realistic PoE2 clipboard item texts.
Run:  python -m pytest tests/   (or: python tests/test_parser.py)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from item_parser import parse_item

UNIQUE = """Item Class: Belts
Rarity: Unique
Headhunter
Heavy Belt
--------
Charm Slots: 1
--------
Requirements:
Level: 50
--------
Item Level: 78
--------
+(25-35) to Strength (implicit)
--------
+(40-60) to maximum Life
+(10-20) to Strength
+(10-20) to Dexterity
When you kill a Rare monster, you gain its Modifiers for 60 seconds
--------
"Man's soul rules from a cavern of bone."
"""

RARE_BOW = """Item Class: Bows
Rarity: Rare
Doom Song
Gemini Bow
--------
Physical Damage: 89-178
Critical Hit Chance: 5.00%
Attacks per Second: 1.20
--------
Requirements:
Level: 62
Dex: 170
--------
Sockets: S S
Item Level: 75
--------
+35% to Fire Resistance
Adds 12 to 24 Physical Damage
+212 to Accuracy Rating
18% increased Attack Speed
+41 to Dexterity
"""

CURRENCY = """Item Class: Stackable Currency
Rarity: Currency
Divine Orb
--------
Stack Size: 7/10
--------
Randomises the numeric values of the random modifiers on an item
--------
Right click this item then left click a magic, rare or unique item to apply it.
"""

GEM = """Item Class: Skill Gems
Rarity: Gem
Uncut Skill Gem
--------
Level: 19
--------
Item Level: 79
--------
Creates a Skill Gem of level 19
"""


def test_unique():
    it = parse_item(UNIQUE)
    assert it.rarity == "Unique" and it.name == "Headhunter"
    assert it.base_type == "Heavy Belt" and it.item_level == 78
    assert it.implicit_mods and "Strength" in it.implicit_mods[0]
    assert any("maximum Life" in m for m in it.explicit_mods)
    assert it.display_name == "Headhunter"


def test_rare():
    it = parse_item(RARE_BOW)
    assert it.rarity == "Rare" and it.base_type == "Gemini Bow"
    assert it.item_level == 75 and it.sockets == "S S"
    assert "+35% to Fire Resistance" in it.explicit_mods
    assert "Adds 12 to 24 Physical Damage" in it.explicit_mods
    assert not any("Physical Damage:" in m for m in it.explicit_mods)


def test_currency():
    it = parse_item(CURRENCY)
    assert it.rarity == "Currency" and it.base_type == "Divine Orb"
    assert it.stack_size == 7 and it.is_stackable


def test_gem_and_garbage():
    assert parse_item(GEM).base_type == "Uncut Skill Gem"
    assert parse_item("hello world") is None
    assert parse_item("") is None


if __name__ == "__main__":
    for fn in [test_unique, test_rare, test_currency, test_gem_and_garbage]:
        fn()
        print(f"PASS {fn.__name__}")
