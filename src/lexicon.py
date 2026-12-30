"""Russian display strings are aliases. All price and inventory keys stay canonical."""
from pathlib import Path
import re
import sys
import unicodedata
from collections import defaultdict

ASSETS=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"assets"


def fold(text):
    return " ".join(unicodedata.normalize("NFKC",text).casefold().replace("ё","е")
                    .replace("’","'").replace("‑","-").split())


names={}
reverse=defaultdict(set)
for row in (ASSETS/"ru.tsv").read_text(encoding="utf-8").splitlines():
    kind,en,ru=row.split("\t")
    names[fold(en)]=ru
    # Two English spellings differ between the client and the exchange.
    key={"Brynabas":"Byrnabas","Splinter of Loratta":"Splinter of Lorrata"}.get(en,en)
    reverse[kind,fold(ru)].add(key)


def display(name):
    level=re.fullmatch(r"(.+) \(Level (\d+)\)",name)
    if level:
        return display(level[1])+f" (ур. {level[2]})"
    if name.endswith(")") and " (" in name and fold(name) not in names:
        prefix,base=name[:-1].rsplit(" (",1)
        return prefix+" ("+names.get(fold(base),base)+")"
    return names.get(fold(name),name)


def canonical(name,kind="ITEM"):
    hits=reverse.get((kind,fold(name)),())
    return next(iter(hits)) if len(hits)==1 else name


def matches(query,name):
    return query in fold(name) or query in fold(display(name))


HEADERS={"stack size":"Stack Size","класс предметов":"Item Class","класс предмета":"Item Class","редкость":"Rarity",
         "уровень предмета":"Item Level","качество":"Quality","гнезда":"Sockets",
         "размер стопки":"Stack Size","уровень":"Level","требования":"Requirements",
         "требуется":"Requires","броня":"Armour","уклонение":"Evasion Rating",
         "энергетический щит":"Energy Shield","физический урон":"Physical Damage",
         "стихийный урон":"Elemental Damage","скорость атак":"Attacks per Second","шанс нанесения критического удара":"Critical Hit Chance","урон от стихий":"Elemental Damage","атак в секунду":"Attacks per Second",
         "шанс критического удара":"Critical Hit Chance","дух":"Spirit","примечание":"Note",
         "цена":"Price","дарует умение":"Grants Skill","шанс блока":"Block Chance",
         "уровень путевого камня":"Waystone Tier"}
RARITIES={"обычный":"Normal","волшебный":"Magic","редкий":"Rare","уникальный":"Unique",
          "валюта":"Currency","камень":"Gem","задание":"Quest","гадальная карта":"Divination Card"}
FLAGS={"осквернено":"Corrupted","дважды осквернено":"Corrupted","отражено":"Mirrored",
       "расколотый предмет":"Fractured Item","неопознано":"Unidentified"}


def normalize_clipboard(text):
    result=[]
    for raw in text.lstrip("\ufeff").splitlines():
        line=raw.strip()
        key,sep,val=line.partition(":")
        field=HEADERS.get(fold(key))
        if sep and field:
            val=val.strip()
            if field=="Rarity":
                val=RARITIES.get(fold(val),val)
            if field=="Stack Size":
                # Strip thousands separators only in complete groups. Never
                # turn malformed input such as "1,5" into a stack of 15.
                parts = [part.strip() for part in val.split("/")]
                if len(parts) == 2 and all(re.fullmatch(
                        r"\d{1,9}|\d{1,3}(?:[,\u00a0\u202f ]\d{3}){1,2}", part)
                        for part in parts):
                    val = "/".join(re.sub(r"\D", "", part) for part in parts)
            line=field+": "+val
        elif re.fullmatch(r"неопознано\s*\(ранг\s*\d+\)",fold(line)):
            line="Unidentified"
        else:
            line=FLAGS.get(fold(line),line)
        result.append(line)
    return "\n".join(result)
