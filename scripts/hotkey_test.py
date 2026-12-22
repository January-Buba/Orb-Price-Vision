"""Exercise the Python listener only. No desktop input or system hooks."""
import sys
import time
from pathlib import Path
import keyboard
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from hotkeys import Bindings, codes
from overlay import HOTKEY_DEFAULTS

def event(kind,key):
    code=codes(keyboard,key)[0]
    keyboard._listener.direct_callback(keyboard.KeyboardEvent(kind,code,name=key))
    time.sleep(.025)

if __name__=="__main__":
    keyboard._listener.listen=lambda:None
    triggered=[]
    router=Bindings(keyboard)
    assert router.install(HOTKEY_DEFAULTS,triggered.append)==HOTKEY_DEFAULTS
    print("Copy mapping",keyboard.parse_hotkey([29,46]),keyboard._os_keyboard.scan_code_to_vk.get(46))
    for action,combo in HOTKEY_DEFAULTS.items():
        keys=combo.split("+")
        for key in keys+[keys[-1]]:
            event("down",key)
        assert not triggered
        for key in reversed(keys):
            event("up",key)
        assert triggered==[action],(combo,triggered)
        print(combo,triggered.pop())
    for key in ["w","shift","f11"]:
        event("down",key)
    for key in ["shift","f11","w"]:
        event("up",key)
    assert triggered==["hotkey_loot_new_map"],triggered
    router.close()
