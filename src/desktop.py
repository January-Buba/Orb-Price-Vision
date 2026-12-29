from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import sys
import winreg

u = c.WinDLL("user32", use_last_error=True)
run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"


u.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
EnumProc = c.WINFUNCTYPE(w.BOOL, c.c_void_p, w.LPARAM)


def own_windows(box=None):
    """Every visible window of this program that touches box (screen coordinates)."""
    found=[]
    def visit(hwnd,_):
        pid,r=w.DWORD(),w.RECT()
        u.GetWindowThreadProcessId(w.HWND(hwnd),c.byref(pid))
        if pid.value==me and u.IsWindowVisible(w.HWND(hwnd)) and u.GetWindowRect(w.HWND(hwnd),c.byref(r)):
            if box is None or r.left<box[2] and r.right>box[0] and r.top<box[3] and r.bottom>box[1]:
                found.append(hwnd)
        return True
    me=c.windll.kernel32.GetCurrentProcessId()
    u.EnumWindows(EnumProc(visit),0)
    return found


@contextmanager
def hidden_from_capture(box=None):
    """Keep all our windows out of one screen grab; they stay visible to the player.

    Only for the moment of the grab, so screenshots and recordings still show
    the prices. Needs Windows 10 2004+; older versions capture them as before."""
    handles=own_windows(box)
    try:
        for hwnd in handles:
            u.SetWindowDisplayAffinity(hwnd, 0x11)  # WDA_EXCLUDEFROMCAPTURE
        if handles:
            c.windll.dwmapi.DwmFlush()
        yield
    finally:
        for hwnd in handles:
            u.SetWindowDisplayAffinity(hwnd, 0)


def alt_held():
    return bool(u.GetAsyncKeyState(0x12)&0x8000)


def game_window():
    hwnd=u.FindWindowW("POEWindowClass","Path of Exile 2")
    if not hwnd:
        hwnd=u.FindWindowW(None,"Path of Exile 2")
    return hwnd


def game_pid(hwnd):
    pid=w.DWORD()
    u.GetWindowThreadProcessId(w.HWND(hwnd),c.byref(pid))
    return pid.value


def program_path(hwnd):
    """Full path of the program that owns a window."""
    k=c.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.restype=w.HANDLE
    pid=w.DWORD()
    u.GetWindowThreadProcessId(w.HWND(hwnd),c.byref(pid))
    process=w.HANDLE(k.OpenProcess(0x1000,False,pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        raise c.WinError(c.get_last_error())
    try:
        name=c.create_unicode_buffer(32768)
        size=w.DWORD(len(name))
        if not k.QueryFullProcessImageNameW(process,0,name,c.byref(size)):
            raise c.WinError(c.get_last_error())
        return name.value
    finally:
        k.CloseHandle(process)


def game_active():
    title = c.create_unicode_buffer(512)
    u.GetWindowTextW(u.GetForegroundWindow(), title, len(title))
    return title.value.strip().casefold() in ("path of exile 2", "path of exile 2 (vulkan)", "path of exile 2 (directx12)")


def startup(enable=None):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_READ if enable is None else winreg.KEY_SET_VALUE) as k:
        if enable:
            winreg.SetValueEx(k, "OrbPriceVision", 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                if enable is None:
                    return winreg.QueryValueEx(k, "OrbPriceVision")[0] == f'"{sys.executable}"'
                winreg.DeleteValue(k, "OrbPriceVision")
            except FileNotFoundError:
                return False


class Monitor(c.Structure):
    _fields_ = [('size', w.DWORD), ('rect', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]


def place(win, saved):
    x, y = saved or (win.winfo_pointerx()+24, win.winfo_pointery()+24)
    info = Monitor(c.sizeof(Monitor))
    u.MonitorFromPoint.restype = w.HANDLE
    handle = u.MonitorFromPoint(w.POINT(x,y), 2)
    if u.GetMonitorInfoW(w.HANDLE(handle), c.byref(info)):
        r = info.work
        x = max(r.left, min(x, r.right-win.winfo_reqwidth()))
        y = max(r.top, min(y, r.bottom-win.winfo_reqheight()))
    win.geometry(f"+{x}+{y}")


def transparent(win, enabled):
    handle = u.GetParent(win.winfo_id())
    style = (u.GetWindowLongW(handle, -20) & ~0x40000) | 0x08000080  # NOACTIVATE + TOOLWINDOW, no APPWINDOW
    u.SetWindowLongW(handle, -20, (style | 0x80020) if enabled else (style & ~0x20))

class Tray:
    """One icon on the dashboard's Windows message thread."""
    class Data(c.Structure):
        _fields_ = [("size",w.DWORD),("window",w.HWND),("id",w.UINT),
                    ("flags",w.UINT),("message",w.UINT),("icon",w.HICON),("tip",c.c_wchar*128)]

    def __init__(self, win, icon, restore, exit_app, tr):
        self.exit_app,self.tr=exit_app,tr
        self.win=win
        self.restore=restore
        # Do not subclass Tk's HWND. Reentering Tcl from a Windows callback
        # while Tcl is dispatching messages can terminate the interpreter.
        u.CreateWindowExW.restype=w.HWND
        self.hwnd=w.HWND(u.CreateWindowExW(0x80,"STATIC","Orb Price Vision Tray",
                                          0,0,0,0,0,None,None,None,None))
        if not self.hwnd:
            raise OSError("Tray window unavailable")
        self.pending=None
        self.timer=None
        self.restart=u.RegisterWindowMessageW("TaskbarCreated")
        self.proc=c.WINFUNCTYPE(c.c_ssize_t,w.HWND,w.UINT,c.c_size_t,c.c_ssize_t)(self.dispatch)
        u.SetWindowLongPtrW.restype=c.c_void_p
        u.CallWindowProcW.restype=c.c_ssize_t
        self.previous=u.SetWindowLongPtrW(self.hwnd,-4,self.proc)
        u.LoadImageW.restype=w.HICON
        self.icon=u.LoadImageW(None,str(icon),1,32,32,0x10)
        self.data=self.Data(c.sizeof(self.Data),self.hwnd,1,7,0x8145,self.icon,"Orb Price Vision")
        if not self.previous or not self.send(0):
            self.stop()
            raise OSError("Tray unavailable")
        self.timer=self.win.after(50,self.drain)

    def drain(self):
        self.timer=None
        action,self.pending=self.pending,None
        if not self.previous:return
        if action:action()
        if self.previous:
            self.timer=self.win.after(50,self.drain)

    def send(self, command):
        return c.windll.shell32.Shell_NotifyIconW(command,c.byref(self.data))

    def dispatch(self, hwnd, message, wp, lp):
        if message==0x8145:
            if lp==0x202:
                self.pending=self.restore
            elif lp==0x205:
                self.pending=self.menu
            return 0
        if message==self.restart:
            self.send(0)
        return u.CallWindowProcW(c.c_void_p(self.previous),w.HWND(hwnd),message,c.c_size_t(wp),c.c_ssize_t(lp))

    def notify(self,title,text):
        class Balloon(c.Structure):
            _fields_=self.Data._fields_+[("state",w.DWORD),("mask",w.DWORD),("info",c.c_wchar*256),
                      ("timeout",w.UINT),("title",c.c_wchar*64),("kind",w.DWORD)]
        data=Balloon()
        data.size=c.sizeof(Balloon)
        data.window=self.hwnd
        data.id=1
        data.flags=16
        data.title=title[:62]
        data.info=text[:245]
        data.kind=1
        return c.windll.shell32.Shell_NotifyIconW(1,c.byref(data))

    def menu(self):
        if not self.previous:return
        u.CreatePopupMenu.restype=w.HMENU
        menu=w.HMENU(u.CreatePopupMenu())
        if not menu:return
        try:
            u.AppendMenuW(menu,0,1,self.tr("Открыть","Open"))
            u.AppendMenuW(menu,0,2,self.tr("Выход","Exit"))
            point=w.POINT()
            u.GetCursorPos(c.byref(point))
            u.SetForegroundWindow(self.hwnd)
            action=u.TrackPopupMenu(menu,0x102,point.x,point.y,0,self.hwnd,None)
            u.PostMessageW(self.hwnd,0,0,0)
        finally:
            u.DestroyMenu(menu)
        if action==1:self.restore()
        elif action==2:self.exit_app()

    def stop(self):
        if not self.hwnd:return
        if self.timer is not None:
            self.win.after_cancel(self.timer)
            self.timer=None
        self.send(2)
        if self.previous:
            u.SetWindowLongPtrW(self.hwnd,-4,c.c_void_p(self.previous))
            self.previous=None
        if self.icon:
            u.DestroyIcon(w.HICON(self.icon))
        u.DestroyWindow(self.hwnd)
        self.hwnd=None

