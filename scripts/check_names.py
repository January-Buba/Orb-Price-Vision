"""Audit local market names against the embedded dictionary. No network calls."""
import sys
import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import lexicon
import screen_scan
from item_parser import parse_item

data=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
prices=screen_scan.build_name_index(data["categories"])
failures=[]
for name,price in prices.items():
    category=data["by_name"][name.lower()][1]
    ru=lexicon.display(name)
    header="Уникальный\n"+ru+"\nТяжёлый ремень" if category.startswith("Unique") else "Валюта\n"+ru
    parsed=parse_item("Класс предмета: Тест\nРедкость: "+header)
    found=screen_scan.match_lines([ru],prices)
    if not parsed or parsed.market_name!=name or len(found)!=1 or found[0]["name"]!=name or found[0]["unit_value"]!=price:
        failures.append((name,ru,parsed.market_name if parsed else None,[v["name"] for v in found]))
print(len(prices),"total",len(failures),"failed")
for failure in failures[:40]:
    print(failure)
if failures:
    sys.exit(1)
