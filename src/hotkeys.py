"""Non-suppressing hotkeys for Windows. Only subscribe to configured keys and modifiers."""
import ctypes
import logging

# Windows reports both Control keys as scancode 29, both Alt keys as 56.
MODIFIERS = {29:"ctrl", 42:"shift",54:"shift",56:"alt",91:"win",92:"win"}


def codes(backend,key):
    if len(key)==1 and key.isascii() and key.isalnum():
        # The keyboard library may map e.g. F to a multimedia key under RU.
        scan=ctypes.windll.user32.MapVirtualKeyW(ord(key.upper()),0)
        if scan:
            return (scan,)
    return backend.key_to_scan_codes(key)


class Bindings:
    def __init__(self,backend):
        self.backend=backend
        self.actions={}
        self.mods=set()
        self.pending={}
        self.prepare={}
        self.removers=[]
        self.active=True

    def close(self):
        self.active=False
        for remove in self.removers:
            remove()
        self.removers.clear()
        self.pending.clear()
        self.mods.clear()

    def install(self,bindings,dispatch):
        self.dispatch=dispatch
        registered={}
        for action,combo in bindings.items():
            if not combo:
                continue
            *modifiers,key=combo.split("+")
            try:
                keys=codes(self.backend,key)
            except ValueError:
                logging.warning("Invalid shortcut for %s",action)
                continue
            for code in keys:
                self.actions[code,frozenset(modifiers)]=action
            registered[action]=combo
        for code in set(MODIFIERS) | {k for k,_ in self.actions} | {23}:
            # hook_key uses the callback as a unique removal key.
            self.removers.append(self.backend.hook_key(code,lambda event:self.on_key(event)))
        return registered

    def on_key(self,event):
        if not self.active:
            return
        code=event.scan_code
        down=event.event_type=="down"
        if code in MODIFIERS:
            if down:
                self.mods.add(code)
            else:
                self.mods.discard(code)
        elif down:
            # Snapshot modifiers BEFORE keyboard removes the released key.
            # Ignore auto-repeat and do not require movement keys to be up.
            mods=frozenset(MODIFIERS[n] for n in self.mods)
            if code not in self.pending:
                action=self.actions.get((code,mods))
                # Capture a change counter, never clipboard contents, on the first key-down.
                args=(self.prepare[action](),) if action in self.prepare else ()
                self.pending[code]=(action,args)
        else:
            action,args=self.pending.pop(code,(None,()))
            if action:
                self.dispatch(action,*args)
            elif code==23 and not self.mods and hasattr(self,"on_inventory"):
                self.on_inventory()
