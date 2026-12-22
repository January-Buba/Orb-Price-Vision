"""V11: Ritual uniques + Sovereign Alloy + printed anchor cap."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _m in ('keyboard','tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, screen_scan as sc

def test_printed_anchor_capped_left_panel():
    rows=[{"name":"Greater Regal Orb","count":3,"unit_value":.01,"total":.03,
           "source":"name","rect":(430,215,239,27)}]
    slots=overlay.ctrlf_label_slots(rows,[],1920,1080)
    assert slots[0]["rect"][0] <= 1920*0.34, slots

def test_alloy_single_vote_kept():
    rows=[{"name":n,"count":1,"unit_value":.01,"total":.01,
           "rect":(300,cy-13,246,27),"score":1.0}
          for n,cy in [("Greater Regal Orb",228),("Greater Chaos Orb",309),
                       ("Greater Exalted Orb",390),("Greater Chaos Orb",450),
                       ("Greater Exalted Orb",510)]]
    alloy={"name":"Sovereign Alloy","count":1,"unit_value":.23,"total":.23,
           "rect":(380,340,166,27),"score":1.0}
    out=sc.consensus_printed_matches([rows,[alloy]],1920)
    assert "Sovereign Alloy" in [m["name"] for m in out], out

if __name__=="__main__":
    for n,f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("PASS",n)
