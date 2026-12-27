"""Standalone, per-user removal. Never scan drives or delete a containing folder."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import winreg

NAME="OrbPriceVision"
EXE=NAME+".exe"
RUN=r"Software\Microsoft\Windows\CurrentVersion\Run"
INSTALL=r"Software\Microsoft\Windows\CurrentVersion\Uninstall\OrbPriceVision_is1"
TITLE="Orb Price Vision · Удаление"

def linked(p):
    return p.is_symlink() or bool(p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def validate(folder,manifest):
    binary=folder/EXE
    if not binary.is_file() or linked(folder) or linked(binary) or digest(binary)!=manifest[EXE]:
        raise ValueError(f"В папке нет проверенной копии этой версии Orb Price Vision.\n{folder}")

def portable_files(folder,manifest):
    validate(folder,manifest)
    return [folder/name for name,sha in manifest.items()
            if (folder/name).is_file() and not linked(folder/name) and digest(folder/name)==sha]

def remove_profile(folder):
    # Only the app's fixed LocalAppData subdirectory or the isolated test equivalent.
    if folder.name!=NAME or not folder.is_absolute() or linked(folder):
        raise ValueError("Небезопасный путь к данным. Удаление остановлено.")
    def clear(path):
        for entry in path.iterdir():
            if linked(entry):
                raise ValueError(f"Ссылка пропущена. Проверьте папку вручную.\n{entry}")
            if entry.is_dir():
                clear(entry)
            else:
                entry.unlink()
        path.rmdir()
    clear(folder)

def registered():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,INSTALL) as key:
            path=Path(winreg.QueryValueEx(key,"InstallLocation")[0])
            uninstall=Path(winreg.QueryValueEx(key,"UninstallString")[0].strip('"'))
    except FileNotFoundError:
        return None,None
    if (not path.is_absolute() or uninstall.parent!=path or uninstall.name.lower()!="unins000.exe"
            or not uninstall.is_file() or linked(uninstall) or linked(path) or not uninstall.with_suffix(".dat").is_file()):
        raise ValueError("Проверьте установку Orb Price Vision в параметрах Windows.")
    return path,uninstall

def remove_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE) as key:
            value=winreg.QueryValueEx(key,NAME)[0]
            if isinstance(value,str) and Path(value.strip('"')).name.casefold()==EXE.casefold():
                winreg.DeleteValue(key,NAME)
    except FileNotFoundError:
        pass

def self_test(manifest):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp).resolve()
        profile=folder/NAME
        (profile/"icons").mkdir(parents=True)
        (profile/"icons"/"sample.webp").write_bytes(b"sample")
        (profile/"config.json").write_text("{}")
        (folder/EXE).write_bytes(b"sample")
        (folder/"README.md").write_text("unrelated")
        try:
            validate(folder,manifest)
        except ValueError:
            pass
        else:
            raise RuntimeError("Bad manifest")
        for p in portable_files(folder,{EXE:digest(folder/EXE),"README.md":"other"}):
            p.unlink()
        remove_profile(profile)
        if profile.exists() or (folder/EXE).exists() or not (folder/"README.md").exists():
            raise RuntimeError("Removal verification failed")

def run(manifest):
    from tkinter import messagebox,filedialog
    profile=Path(os.environ["LOCALAPPDATA"])/NAME
    candidates=[]
    installed,uninstaller=registered()
    if installed:validate(installed,manifest)
    here=Path(sys.executable).resolve().parent
    for folder in (here,here/"Portable"):
        if (folder/EXE).is_file() and folder!=installed:
            validate(folder,manifest)
            candidates.append(folder)
    if not candidates and messagebox.askyesno(TITLE,"Выбрать папку с Portable этой версии?\n\nЕсли у вас только установленная версия или нужно очистить оставшийся профиль, нажмите «Нет»."):
        chosen=filedialog.askdirectory(title="Папка с OrbPriceVision.exe",mustexist=True)
        if not chosen:return
        folder=Path(chosen).resolve()
        if folder!=installed:
            validate(folder,manifest)
            candidates.append(folder)
    lines=[]
    if installed:lines.append(f"Установленная программа и её ярлыки\n{installed}")
    for folder in candidates:lines.append(f"Файлы Portable этой версии\n{folder}")
    if profile.exists():
        if linked(profile):raise ValueError("Папка профиля является ссылкой.")
        lines.append(f"Все данные в папке профиля, включая настройки, историю, снимки и кэш\n{profile}")
    lines.append("Автозапуск Orb Price Vision")
    if not messagebox.askyesno(TITLE,"Удалить без возможности восстановления?\n\n"+"\n\n".join(lines)+
          "\n\nСначала закройте Orb Price Vision через трей → Выход. Скачанные архивы и этот файл останутся.",icon="warning",default="no"):
        return
    mutex=ctypes.WinDLL("kernel32",use_last_error=True)
    mutex.CreateMutexW.restype=ctypes.c_void_p
    handle=mutex.CreateMutexW(None,False,"Local\\OrbPriceVision"+hashlib.sha256(str(profile).encode()).hexdigest()[:20])
    if not handle or ctypes.get_last_error()==183:
        raise ValueError("Закройте приложение через трей → Выход и повторите удаление.")
    if installed:
        validate(installed,manifest)
        subprocess.run([str(uninstaller),"/SILENT","/NORESTART"],check=True)
        if (installed/EXE).exists() or registered()[0]:
            raise ValueError("Удаление установленной версии не завершено.")
    for folder in candidates:
        for path in portable_files(folder,manifest):
            path.unlink()
    remove_startup()
    if profile.exists():remove_profile(profile)
    messagebox.showinfo(TITLE,"Удаление завершено. Другие папки и скачанные архивы сохранены.")

if __name__=="__main__":
    manifest=json.loads((Path(sys._MEIPASS)/"portable-files.json").read_text(encoding="utf-8-sig"))
    if sys.argv[1:]==["--self-test"]:
        self_test(manifest)
    else:
        import tkinter as tk
        from tkinter import messagebox
        root=tk.Tk()
        root.withdraw()
        try:
            run(manifest)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            messagebox.showerror(TITLE,"Не всё удалось удалить.\n"+str(error))
        root.destroy()
