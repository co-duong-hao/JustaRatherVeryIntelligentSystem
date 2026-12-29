"""Per-user Windows Startup shortcut, reversible without administrator rights."""

import sys
from pathlib import Path

import pythoncom
from win32com.client import Dispatch

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / ".venv/Scripts/pythonw.exe"
ARGS = f'-X utf8 "{ROOT / "launch.py"}" --no-browser'
NAME = "J.A.R.V.I.S. - Hey Jarvis.lnk"


def startup(enable=None):
    pythoncom.CoInitialize()
    try:
        return _shortcut(enable)
    finally:
        pythoncom.CoUninitialize()


def _shortcut(enable):
    shell = Dispatch("WScript.Shell")
    path = Path(shell.SpecialFolders("Startup")) / NAME
    shortcut = shell.CreateShortcut(str(path))
    if path.exists():
        owned = Path(shortcut.TargetPath) == TARGET and shortcut.Arguments == ARGS
        if not owned:
            if enable is not None:
                raise FileExistsError(
                    "Existing shortcut belongs to another installation"
                )
            return False
    if enable is False:
        path.unlink(missing_ok=True)
    elif enable is True:
        shortcut.TargetPath = str(TARGET)
        shortcut.Arguments = ARGS
        shortcut.WorkingDirectory = str(ROOT)
        shortcut.Description = "J.A.R.V.I.S. • Hey Jarvis"
        shortcut.WindowStyle = 7
        shortcut.Save()
    return path.exists()


if __name__ == "__main__":
    flag = {"--enable": True, "--disable": False}.get(sys.argv[-1])
    print("Windows Startup:", startup(flag))
