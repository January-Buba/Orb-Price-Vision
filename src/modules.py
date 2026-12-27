"""Functions the player can switch on and off."""

# setting, hotkey, title, description
MODULES=(
    ("price_check","hotkey_price_check",("Оценка предметов","Item prices"),
     ("Цена предмета под курсором по poe.ninja. Оценённые предметы попадают в добычу.","poe.ninja price of the item under the cursor. Priced items enter loot.")),
    ("stash_scan","hotkey_scan",("Скан тайника и наград","Stash and reward scan"),
     ("Цены на всех предметах открытой вкладки, инвентаря или окна наград за один снимок.","Prices on every item of the open tab, inventory or reward window from one capture.")),
    ("live_ritual",None,("Скан Ритуала","Ritual scan"),
     ("Цены и таблица наград появляются сами, когда открыто окно Даров.","Prices and the reward table appear by themselves in the Favours window.")),
    ("live_runes",None,("Рунотворческие комбинации","Runeshape combinations"),
     ("Цены появляются сами рядом со списком комбинаций.","Prices appear by themselves beside the combination list.")),
    ("map_mods","hotkey_map",("Свойства карты","Map modifiers"),
     ("Панель свойств и опасных боссов на карте и для путевого камня по клавише оценки предмета.","Modifiers and dangerous bosses on the map, and for a waystone with the item price key.")),
    ("deals",None,("Выгодный обмен","Best exchange"),
     ("Вкладка «Обмен»: за какую валюту дешевле купить и выгоднее продать предмет.","The Exchange page: which currency buys an item cheapest and sells it best.")),
)


def key_works(cfg,key):
    """A hotkey is silent while its module is off; the price key also opens waystones."""
    return {"hotkey_price_check":cfg["price_check"] or cfg["map_mods"],"hotkey_scan":cfg["stash_scan"],"hotkey_map":cfg["map_mods"]}.get(key,True)
