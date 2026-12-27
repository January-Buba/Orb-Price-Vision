"""Build the bilingual lookup from EE2 a025aeb renderer/public/data/{en,ru}/stats.ndjson."""
from pathlib import Path
import json
import re
from collections import defaultdict

root=Path(__file__).resolve().parents[1]
forms=defaultdict(set)
conditional=defaultdict(set)
for lang in ("ru","en"):
    for row in (root/"build"/f"{lang}-stats.ndjson").read_text(encoding="utf-8-sig").splitlines():
        obj=json.loads(row)
        tests=obj.get("resolve",{}).get("test")
        for i,stat in enumerate(obj.get("stats",[obj])):
            trade=stat.get("trade",{})
            if trade.get("option") or stat.get("better")!=1:
                continue
            for kind in ("explicit","implicit","rune","fractured","crafted","desecrated","enchant"):
                ids=trade.get("ids",{}).get(kind,[])
                for matcher in stat.get("matchers",[]):
                    line=matcher.get("string","").strip()
                    if matcher.get("negate") or "value" in matcher or "\n" in line:
                        continue
                    if line.count("#")==2 and not re.search(r"# (?:to|до) #|#-#",line):
                        continue
                    if line.count("#") not in (1,2):
                        continue
                    for key in ids:
                        if re.fullmatch(kind+r"\.stat_\d+",key):
                            forms[kind,line].add(key)
                            if tests in (["WEAPON",None],["ARMOUR",None],["Amulet",None]):
                                conditional[tests[0],i,kind,line].add(key)
rows=[key+"\t"+line for (_,line),keys in forms.items() if len(keys)==1 for key in keys]
(root/"assets"/"trade_stats.tsv").write_text("\n".join(sorted(rows))+"\n",encoding="utf8")
extra=[f"{test}\t{i}\t{next(iter(ids))}\t{line}" for (test,i,kind,line),ids in conditional.items() if len(ids)==1]
(root/"assets"/"trade_conditions.tsv").write_text("\n".join(sorted(set(extra)))+"\n",encoding="utf8")
print(len(rows),len(extra))
