from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
import army_field as a
import preferences
import workshop


def test_binding_migration():
    saved=preferences.clean({"hotkey_expedition":"f7"})
    assert saved["hotkey_army"]=="f7" and saved["hotkey_expedition"]=="shift+f7"
    assert preferences.clean(saved)==saved
    custom=preferences.clean({"hotkey_expedition":"ctrl+u","hotkey_ritual":"f7"})
    assert custom["hotkey_expedition"]=="ctrl+u" and custom["hotkey_ritual"]=="f7"
    assert custom["hotkey_army"]=="shift+f7"


def test_rejects_empty_board():
    assert a.scan(Image.new("RGB",(1280,720))) is None


def test_deployment_uses_each_card_once():
    units=workshop.data()["troops"]
    teams=[a.Stack(t,0,0,10) for t in units[:8]]
    team=[None,teams[1],teams[2],None,teams[4],None,None,teams[7]]
    order=a.plan(team,teams)
    assert sorted(i for i in order if i>=0)==[1,2,4,7]
    assert all(i<0 or order[col]>=0 for col,i in enumerate(order[4:]))
    assert sorted(a.plan(teams,teams))==list(range(8))


def test_front_melee_protects_back():
    table={t["id"]:t for t in workshop.data()["troops"]}
    archer=a.Stack(table["Ezomyte/GuardArcherUpgrade"],0,0,10)
    knight=a.Stack(table["Ezomyte/Knight"],0,0,10)
    result=a.plan([archer]*4+[knight]*4,[knight]*8)
    assert set(result[:4])=={4,5,6,7}
    assert set(result[4:])==set(range(4))


def test_siege_reserves_seventh_in_both_modes():
    import strategy
    units=[a.Stack(t,0,0,30) for t in workshop.data()["troops"][:8]]
    teams=(units,units[::-1])
    plans=strategy.battle(teams,6)["plans"]
    for order in [a.plan(*teams,6),*(p["order"] for p in plans)]:
        assert order[6]==a.SIEGE
        assert len({i for i in order if i>=0})==7
    assert a.siege_position(Image.new("RGB",(1280,720))) is None


def test_mission_count_plaque_grids():
    import mission
    import numpy as np
    field=np.zeros((1310,1850),np.uint8)
    for y in (464,557):
        for x in (276,384,492,600):
            field[y,x-18:x+19]=220
    assert list(mission.grids(field))==[([276,384,492,600],464,557,108)]
    field[557]=0
    assert not list(mission.grids(field))


def test_siege_guard_reports_all_trials():
    import strategy
    units=[a.Stack(t,0,0,i+12) for i,t in enumerate(workshop.data()["troops"][:8])]
    result=strategy.battle([units,units[::-1]],6)
    win,save,guard,cards=result["plans"]
    assert guard["mode"]=="guard" and cards["mode"]=="cards"
    for p in result["plans"]:
        assert 0<=p["guard_win"]<=p["win"]<=1
        assert p["guard_win"]<=guard["guard_win"]
        assert len(p["health_lost"])==8 and p["health_lost"][6]==0
        assert all(0<=v<=1 for v in p["health_lost"])
    ordinary=strategy.battle([units,units[::-1]])
    assert len(ordinary["plans"])==3
    assert all(p["guard_win"] is None for p in ordinary["plans"])


def test_partial_armies_with_siege_and_missing_counts():
    units = [a.Stack(t, 0, 0, 12) for t in workshop.data()["troops"][:8]]
    units[2].count = None
    own = [units[0], None, units[2], *units[3:]]
    enemy = [None, units[1]]
    teams, order, stats, _ = a.calculate((own, enemy), 6, None, True)
    assert stats is None and order[6] == a.SIEGE
    assert sorted(i for i in order if i >= 0) == [0, 2, 3, 4, 5, 6, 7]
    assert len(teams[1]) == 8 and len(enemy) == 2
    assert len(a.targets(teams[1], 1280)) == 8
    for sides in ((own, [None]*8), ([], enemy)):
        assert a.calculate(sides, 6, None, True) == (None,)*4
