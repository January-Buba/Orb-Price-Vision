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
