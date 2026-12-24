import map_info
import preferences
from item_parser import parse_item

EN="""Item Class: Waystones
Rarity: Rare
Grim Passage
Waystone (Tier 15)
--------
Revives Available: 2 (augmented)
Item Rarity: +38% (augmented)
Pack Size: +12% (augmented)
Waystone Drop Chance: +95% (augmented)
--------
Item Level: 80
--------
Players in Area are 20% Delirious (enchant)
--------
Monsters have 85% increased Critical Hit Chance
Monsters have +15% Critical Damage Bonus
-4% maximum Player Resistances
Monsters fire 2 additional Projectiles
Area has a brand new effect
--------
Can be used in a Map Device, allowing you to enter a Map. Waystones can only be used once.
--------
Corrupted
"""
RU="""Класс предмета: Путевые камни
Редкость: Редкий
Мрачный путь
Путевой камень (Ур. 15)
--------
Доступно возрождений: 2 (augmented)
Редкость предметов: +38% (augmented)
Размер групп монстров: +12% (augmented)
--------
Уровень предмета: 80
--------
{ Префикс "Гибельный" (Ранг: 1) }
Монстры имеют 85(80—120)% повышение шанса критического удара
+15(11-15)% к бонусу критического урона монстров
{ Суффикс }
-4% максимум сопротивлений игроков
Монстры выпускают дополнительных снарядов: 2
--------
Можно использовать в картоходе, чтобы открыть карту.
"""


def read(text):
    return map_info.read(parse_item(text))


def test_english_and_russian_maps_read_alike():
    en,ru=read(EN),read(RU)
    assert en.tier==ru.tier=="15" and en.corrupted and not ru.corrupted
    assert en.properties=={"revives":"2","rarity":"+38%","pack":"+12%","waystones":"+95%"}
    assert ru.properties=={"revives":"2","rarity":"+38%","pack":"+12%"}
    assert ru.mods=={"crit":"85%/15%","max-res":"4%","projectiles":"2"} and ru.unknown==[]
    assert en.mods=={**ru.mods,"delirious":"20%"} and en.unknown==["Area has a brand new effect"]
    assert map_info.MODS["max-res"].text("ru",ru.mods["max-res"])=="Макс. сопр.: -4%"


def test_repeated_lines_add_up_and_lines_without_a_number_keep_the_name():
    lines="10% more Pack size\n6% more Pack size\nArea contains an additional Shrine"
    mods=read(EN.replace("Monsters fire 2 additional Projectiles",lines)).mods
    assert mods["pack-size"]=="16%"
    assert map_info.MODS["shrine"].text("ru",mods["shrine"])=="Доп. алтари"


def test_other_items_and_plain_waystones_keep_the_price_check():
    plain="Item Class: Waystones\nRarity: Normal\nWaystone (Tier 3)\n--------\nItem Level: 67\n--------\nCan be used in a Map Device."
    assert read(plain) is None
    assert read("Item Class: Stackable Currency\nRarity: Currency\nOmen of Waystones\n--------\nStack Size: 1/10") is None
    assert read("Item Class: Bows\nRarity: Rare\nDoom Song\nGemini Bow\n--------\nItem Level: 75\n--------\n10% increased Monster Damage") is None


def test_unidentified_waystone():
    item=read("Класс предмета: Путевые камни\nРедкость: Редкий\nПутевой камень (Ур. 9)\n--------\nУровень предмета: 73\n--------\nНеопознано")
    assert item.unidentified and item.tier=="9" and not item.mods and not item.unknown


def test_excluded_and_ranked_mods():
    cfg={"map_hidden":["crit"],"map_levels":{"projectiles":4,"max-res":0}}
    groups=map_info.shown(read(RU),cfg)
    assert [(g,[(m.id,lv) for m,_,lv in rows]) for g,rows in groups]==[("player",[("max-res",0)]),("monsters",[("projectiles",4)])]


def test_settings_keep_only_known_mods():
    cfg=preferences.clean({"map_hidden":["crit","gone",[]],"map_levels":{"crit":3,"gone":1,"life":9,"speed":True}})
    assert cfg["map_hidden"]==["crit"] and cfg["map_levels"]=={"crit":3}
    assert preferences.clean({"map_hidden":"crit"})["map_hidden"]==[]


def test_every_mod_has_both_languages():
    import re
    for mod in (m for m in map_info.MODS.values() if m.group!="boss"):
        assert mod.group in map_info.GROUPS and mod.level in map_info.LEVELS
        assert re.search("[а-я]",mod.ru) and mod.en.isascii()
    assert "" not in map_info.PATTERNS
    for pattern in map_info.PATTERNS:
        assert map_info.template(pattern.replace("#","5%"))[0]==pattern


def test_exile_ui_list_stays_separately_selectable():
    mods=read(EN.replace("Monsters fire 2 additional Projectiles","Area contains 5 additional packs of Undead\nArea contains 4 additional packs of Beasts\n20% increased Magic Pack Size\n30% increased amount of Rare Chests\nUnique Monsters have 1 additional Modifier")).mods
    assert {"packs-undead":"5","packs-beast":"4","magic-pack-size":"20%","rare-chests":"30%","unique-mods":"1"}.items()<=mods.items()
