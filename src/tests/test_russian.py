import re
import pytest
import lexicon
import locales
from item_parser import parse_item
from price_sources import EXCHANGE_CATEGORIES, UNIQUE_CATEGORIES
from screen_scan import match_lines
from stash_scan import _parse_level_label_boxes
from overlay import HOTKEY_ACTIONS, hotkey_warnings
from valuation import compare


@pytest.mark.parametrize("title,expected",[
    ("Большая сфера хаоса","Greater Chaos Orb"),("Совершенная сфера возвышения","Perfect Exalted Orb"),
    ("Предзнаменование света","Omen of Light"),("Сущность пламени","Essence of Flames"),
    ("Камень Разлома","Breachstone"),("Зеркало Каландры","Mirror of Kalandra")])
def test_stack(title,expected):
    text=f"\ufeffКласс предмета: Валюта\r\nРедкость: Валюта\r\n{title}\r\n--------\r\nРазмер стопки: 1\u202f234 / 5000"
    item=parse_item(text)
    assert item.raw==text and item.market_name==expected and item.stack_size==1234
    assert lexicon.display(expected)==title


@pytest.mark.parametrize("title,expected",[
    ("Охотник за головами","Headhunter"),("Барнабас","Byrnabas"),
    ("Осколок Лоратты","Splinter of Lorrata"),("Клятва Наомы","Vow of Naoma")])
def test_unique(title,expected):
    item=parse_item(f"Класс предмета: Ремни\nРедкость: Уникальный\n{title}\nТяжелый ремень\n--------\nКачество: +16%\nГнёзда: S S\nУровень предмета: 82\n--------\n+15 к силе (расколотое)\nОсквернено")
    assert item.market_name==expected and item.base_type=="Heavy Belt"
    assert item.quality==16 and item.item_level==82 and item.sockets=="S S" and item.corrupted
    assert item.explicit_mods==["+15 к силе"]


def test_gem():
    item=parse_item("Класс предметов: Камни умений\nРедкость: Камень\nНеограненный камень умения\n--------\nУровень: 19")
    assert item.market_name=="Uncut Skill Gem (Level 19)"
    assert item.base_type=="Uncut Skill Gem"
    assert _parse_level_label_boxes([("УРОВЕНЬ",0,10,70,20),("19",80,10,20,20)],1,0,1)[0][1]==19


def test_rare():
    item=parse_item("Класс предмета: Кольца\nРедкость: Редкий\nСфера хаоса в огне\nЖелезное кольцо\n--------\nУровень предмета: 80\nНеопознано (Ранг 3)")
    assert item.name=="Сфера хаоса в огне" and item.rarity=="Rare" and item.unidentified


@pytest.mark.parametrize("count",["х5","5Х","× 5","5x","x5"])
def test_match_ru(count):
    matches=match_lines([("Бoльшая сфера хаоса "+count,10,15,250,20)],
                        {"Chaos Orb":1,"Greater Chaos Orb":2})
    assert matches[0]["name"]=="Greater Chaos Orb" and matches[0]["total"]==10
    assert matches[0]["rect"]==(10,15,250,20)


def test_bilingual_merge():
    matches=match_lines([("Сфера хаоса",0,5,120,18),("Chaos Orb",0,5,120,18)],{"Chaos Orb":1})
    assert len(matches)==1 and matches[0]["name"]=="Chaos Orb"


def test_hotkey_text():
    for _,action in HOTKEY_ACTIONS:
        assert re.search("[а-я]",locales.translate(action))
    for combo in ["f5","f9","ctrl+d","ctrl+c","alt+f4","win+e","esc","q",""]:
        for warning in hotkey_warnings(combo,"hotkey_settings"):
            assert re.search("[а-я]",locales.translate(warning)),warning


def test_categories_and_currency():
    for category in EXCHANGE_CATEGORIES+UNIQUE_CATEGORIES:
        assert re.search("[а-я]",locales.translate(category))
    assert compare("10 возв.; 2 хаос; 0,1 бож.",{"exalted":100,"chaos":20})[0]==.1
    assert locales.translate("1 div = 20 chaos = 300 ex")=="1 бож. = 20 хаос = 300 возв."
    assert locales.translate("Prices 23 min old")=="Цены 23 мин назад"
    assert locales.translate("Inventory: 1 div")=="Инвентарь: 1 бож."
