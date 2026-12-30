from overlay import HOTKEY_ACTIONS
import re
import lexicon

CATEGORIES={
    "∗":"Все категории","Currency":"Валюта","Fragments":"Фрагменты","Runes":"Руны",
    "Essences":"Сущности","Expedition":"Экспедиция","Ritual":"Ритуал",
    "LineageSupportGems":"Династические камни поддержки",
    "UncutGems":"Неогранённые камни","SoulCores":"Ядра душ","Idols":"Идолы","Breach":"Разлом",
    "Delirium":"Делириум","Abyss":"Бездна","Verisium":"Веризий","Forgemarks":"Материалы кузницы",
    "UniqueWeapons":"Уникальное оружие","UniqueArmours":"Уникальная броня",
    "UniqueAccessories":"Уникальные украшения","UniqueFlasks":"Уникальные флаконы",
    "UniqueJewels":"Уникальные самоцветы","UniqueCharms":"Уникальные обереги",
    "UniqueSanctumRelics":"Уникальные реликвии","UniqueTablets":"Уникальные скрижали",
    "PrecursorTablets":"Скрижали Предтеч"
}
RU = dict(zip((label for _,label in HOTKEY_ACTIONS), (
    "Оценить предмет","Сканировать экран","Обмен валют","Валюта","Экспедиция","Ритуал","Бездна","Разлом","Расстановка армии","Храм · путь к Атзири","Новая карта","Моды карты: скрыть / показать","Обновить цены","Скрыть панель и метки","Горячие клавиши")))
RU.update({
    "Loot session (per map)":"Добыча по картам", "New map":"Новая карта","Reset session":"Сбросить сессию",
    "Currency prices":"Валюта", "Expedition prices (verisium, alloys, flux, logbooks)":"Экспедиция",
    "Ritual rewards (omens by value)":"Ритуал", "Abyss prices (bones, gazes by value)":"Бездна",
    "Breach prices (catalysts by value)":"Разлом", "Smart scan":"Сканирование", "Stash scan":"Тайник",
    "Fetching icon list from poe.ninja…":"Получение списка значков…","Preparing icon templates…":"Подготовка шаблонов…",
    "Downloading icon database…":"Загрузка значков…","(one-time, refreshed weekly)":"(обновление раз в неделю)",
    "Maps done":"Завершено карт", "Best drop":"Лучшая находка","Session ":"Сессия ", "Items ":"Предметов ",
    "Nothing yet — checked items appear here.":"Оценённые предметы появятся здесь.",
    "Combined total:":"Общая стоимость:", "Total on screen:":"Всего на экране:", "Total:":"Итого:", "Map #":"Карта №",
    "League:":"Лига:", "Best pick":"Лучший выбор", "Inventory scan":"Инвентарь","Inventory":"Инвентарь",
    "Stash tab":"Вкладка тайника","Stash":"Тайник"," total:":" всего:",
    "Fetching prices…":"Получение цен…","Currency exchange":"Обмен валют", "Prices":"Цены",
    "Reset defaults":"Восстановить", "Close":"Закрыть", "Press keys…":"Нажмите клавиши…",
    "Smart scan unavailable":"Сканирование недоступно","Screen scan unavailable":"Сканирование экрана недоступно",
    "Stash scan unavailable":"Сканирование тайника недоступно","Smart scan error":"Ошибка сканирования",
    "Screen scan error":"Ошибка сканирования экрана","Stash scan error":"Ошибка сканирования тайника",
    "Screen scan":"Сканирование экрана","Scanning… (fetching prices)":"Получение цен…",
    "Scanning stash… (fetching prices)":"Получение цен для тайника…","Scanning stash + inventory…":"Проверка тайника и инвентаря…",
    "Scanning…":"Сканирование…","Loading prices…":"Загрузка цен…","Nothing priced found on screen.":"На экране нет предметов с известной ценой.",
    "Nothing priced found":"Нет предметов с известной ценой",
    "Ctrl+F auto-detects stash / reward / printed windows. Gear rewards aren't icon-priced — use the price check hotkey for those.":"Откройте тайник или окно наград и повторите сканирование. Для снаряжения используйте оценку под курсором.",
    "No occupied stash slots detected.":"Не найдены заполненные ячейки тайника.",
    "Open your stash (any tab) and press Ctrl+F again.":"Откройте вкладку тайника и повторите сканирование.",
    "No occupied slots detected.":"Нет заполненных ячеек.","Slots found but no icons recognized.":"Ячейки найдены, значки не распознаны.",
    "no poe.ninja price":"нет цены","poe.ninja prices":"цены poe.ninja",
    " occupied slots, ":" занятых ячеек, "," unrecognized ":" не распознано ",
    "(gear/rare icons aren't priced)":"(редкое снаряжение требует отдельной оценки)",
    " reward icons unrecognized (gear — use price check)":" значков наград не распознано. Оцените снаряжение отдельно.",
    "Estimate only — check anything valuable to confirm.":"Стоимость приблизительная. Проверьте ценные находки отдельно.",
    "What 1 div buys":"Что можно купить за 1 div","Top exchange items (all categories)":"Самые дорогие предметы обмена",
    "Best to sell for chaos (0.5–3 chaos each)":"Для продажи за сферы хаоса (0,5–3 за штуку)",
    " each":" за шт."," to refresh":" — обновить","poe.ninja, refreshes ~hourly upstream; ":"poe.ninja, данные обновляются примерно раз в час, ",
    " revalidates":" — проверить","Revalidated with poe.ninja.":"Цены сверены с poe.ninja.",
    "Already revalidated <30s ago — background checks run every 2 min; poe.ninja data only changes ~hourly upstream.":"Цены уже проверены менее 30 секунд назад. Фоновая проверка выполняется каждые две минуты.",
    "not fetched yet":"данных пока нет","just now":"только что","online":"на связи","offline":"нет связи","partial":"неполные данные",
    " / button: new map. ":" — новая карта. ","/click closes.":" — закрыть."," avg ":" в среднем ","/map":" за карту",
    "No data.":"Нет данных.","(unbound)":"(не назначено)","Capture cancelled.":"Назначение отменено.",
    "Keybinds reset to defaults (saved).":"Стандартные сочетания восстановлены.",
    "Press the new combination for ":"Нажмите новое сочетание для действия ",
    "(Delete unbinds, Esc cancels).":"(Delete — снять, Esc — отменить).",
    " is already bound to ":" уже назначено действию "," — pick another combination.":" — выберите другое сочетание.",
    " (saved).":" (сохранено).","Unbound: you can only reopen this via config.json + restart.":"Клавиша снята. Используйте главное окно.",
    "F5 is Exiled Exchange 2's /hideout by default.":"В Exiled Exchange 2 клавиша F5 по умолчанию отправляет /hideout.",
    "F9 is Exiled Exchange 2's /exit by default (boots you to character selection) — rebind it in EE2's Chat tab or pick another key.":"В Exiled Exchange 2 клавиша F9 отправляет /exit и возвращает к выбору персонажа. Измените сочетание.",
    "Ctrl+D is Exiled Exchange 2's price check by default.":"В Exiled Exchange 2 клавиши Ctrl+D вызывают оценку.",
    "Ctrl+C is the game's copy-item shortcut; binding it here will fight price check.":"Ctrl+C копирует предмет в игре. Выберите другое сочетание.",
    "Alt+F4 closes the focused window.":"Alt+F4 закрывает активное окно.","Win combos are often reserved by Windows.":"Сочетания с Win могут быть заняты системой.",
    "Esc also closes game windows/menus.":"Esc также закрывает игровые окна и меню.",
    "Plain letter/number keys fire while typing in chat — a modifier or F-key is safer.":"Одиночная клавиша сработает в чате. Используйте модификатор или функциональную клавишу.",
    "Tray unavailable":"Системный трей недоступен","Orb Price Vision JSON":"Выберите JSON с настройками Orb Price Vision",
    "JSON object required":"Ожидался объект JSON","10 ex; 2 chaos; 0.1 div":"10 ex; 2 chaos; 0,1 div",
    "Нет курса / Missing rate: ":"Неизвестен курс валюты ","Цена вне диапазона / Invalid price":"Цена вне допустимого диапазона",
    "Offline · Нет локальных цен":"Нет сохранённых цен. Подключите poe.ninja.",
    "Retry after 30 s":"Повторите через 30 секунд","Retry later":"Повторите попытку позже",
    "poe.ninja returned no price data":"Нет цен для этой лиги. Проверьте подключение и название лиги.",
    "Icon download incomplete. Please retry.":"Загрузка значков прервана. Повторите попытку.",
    "Download paused":"Загрузка приостановлена","Paused":"Загрузка приостановлена",
    "Refresh failed:":"Ошибка обновления:","poe.ninja unavailable:":"Сервис poe.ninja недоступен:",
    "Something went wrong:":"Ошибка:","Try again; if it repeats, restart the overlay.":"Повторите попытку или перезапустите приложение.",
    "OCR failed:":"Ошибка распознавания:","icon matching failed:":"Ошибка сопоставления значков:",
    "Screenshot failed:":"Не удалось получить снимок:"," unavailable":" недоступно"," error":" — ошибка",
})
# Longest phrases first. Keep unmatched game text and hotkey names intact.
PHRASES=re.compile("|".join(map(re.escape,sorted(RU,key=len,reverse=True))))
CATS=re.compile(r"\b(?:"+"|".join(re.escape(c) for c in CATEGORIES if c!="∗")+r")\b")
UNITS={"div/h":"бож./ч","div":"бож.","chaos":"хаос","ex":"возв.","items":"предм.","min":"мин"}


def abbreviate(text,units):
    """Player's own currency names in English text: only where a unit stands."""
    return re.sub(r"(?<=\d )(?:div|chaos|ex)\b|\bdiv(?=/h\b)|(?<=\()div(?=\))",lambda m:units[m[0]],text)


def translate(text,units=None):
    units={**UNITS,**units,"div/h":units["div"]+"/ч"} if units else UNITS
    shorten=lambda s:re.sub(r"\b(div/h|div|chaos|ex|items|min)\b",lambda m:units[m[0]],s)
    if text in RU:
        return shorten(RU[text])
    if text in CATEGORIES:
        return CATEGORIES[text]
    text=re.sub(r"(\d+(?:\.\d+)?)\s*(s|min|h) old",lambda m:m[1]+" "+{"s":"с","min":"мин","h":"ч"}[m[2]]+" назад",text)
    text=re.sub(r"(\d+)h(\d\d)",r"\1 ч \2 мин",text)
    text=re.sub(r"…and (\d+) more",r"…ещё \1",text)
    text=re.sub(r"Matching (\d+) stash icons…",r"Сопоставление значков тайника (\1)…",text)
    text=re.sub(r"Aligning (\d+) unmatched slots…",r"Уточнение положения ячеек (\1)…",text)
    text=re.sub(r"Reading stack counts \((\d+) items\)…",r"Подсчёт стопок (\1)…",text)
    text=PHRASES.sub(lambda m:RU[m[0]],text)
    text=CATS.sub(lambda m:CATEGORIES[m[0]],text)
    return shorten(text)


def friendly_error(detail):
    if "OCR" in detail or "recognizer" in detail:
        return "Не удалось распознать текст. Проверьте язык и компоненты распознавания Windows."
    if "Screenshot" in detail or "ImageGrab" in detail:
        return "Снимок недоступен. Проверьте оконный режим игры."
    if "icon" in detail.lower():
        return "Не удалось загрузить значки. Проверьте подключение и повторите попытку."
    if "HTTP" in detail or "urlopen" in detail:
        return "Ошибка сети. Проверьте подключение и повторите попытку."
    translated=translate(detail)
    if re.search(r"[a-zA-Z]{5,}",translated.replace("Windows","").replace("ninja","")):
        import logging
        logging.warning("Operation failed: %s",detail[:300])
        return "Не удалось выполнить операцию. Подробности в журнале vision.log."
    return translated
