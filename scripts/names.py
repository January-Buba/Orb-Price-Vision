"""Rebuild the bundled name pairs from a local, pinned EE2 items.ndjson."""
import json
import sys
from pathlib import Path

# Additional names verified manually against the Russian PoE2DB pages.
EXTRA = {"Splinter of Lorrata":"Осколок Лоратты","Horns of Brynden":"Рога Бриндена","Pledge of Absolution":"Обет прощения","Reverie":"Грёза","The Biting Gale":"Кусачий шквал","Vow of Naoma":"Клятва Наомы","Byrnabas":"Барнабас","Molten Tenet":"Литой догмат","Safrin's Resolve":"Решимость Сафрина"}
EXTRA.update({"Zaida's Longevity":"Долгожительство Заиды","Eshtera's Path":"Путь Эштеры"})
rows=set()
for line in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines():
    if not line.strip():
        continue
    entry=json.loads(line)
    en=entry.get("refName")
    if en and entry.get("name"):
        rows.add((entry["namespace"], en, EXTRA.get(en,entry["name"])))
for en,ru in EXTRA.items():
    rows.add(("UNIQUE",en,ru))
target=Path(__file__).resolve().parents[1]/"assets"/"ru.tsv"
target.write_text("".join("\t".join(row)+"\n" for row in sorted(rows)),encoding="utf8")
print(len(rows))

