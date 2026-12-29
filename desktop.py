"""Windows accessibility actions. Input comes only from the local voice loop."""

import ctypes
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes as w
from pathlib import Path

import psutil
import win32api
import win32con as wc
import win32gui as gui
import win32process

from assistant_tools import APPS, SITES, english_numbers, fold, spoken_times
from grid import cell, monitors

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.OpenInputDesktop.restype = w.HANDLE
user32.CloseDesktop.argtypes = [w.HANDLE]
user32.GetUserObjectInformationW.argtypes = [
    w.HANDLE,
    ctypes.c_int,
    w.LPVOID,
    w.DWORD,
    ctypes.POINTER(w.DWORD),
]
ROOT = Path(__file__).resolve().parent


def unlocked():
    desk = user32.OpenInputDesktop(0, False, 0x1)
    if not desk:
        return False
    try:
        name = ctypes.create_unicode_buffer(256)
        needed = w.DWORD()
        return (
            bool(
                user32.GetUserObjectInformationW(
                    desk, 2, name, ctypes.sizeof(name), ctypes.byref(needed)
                )
            )
            and name.value.lower() == "default"
        )
    finally:
        user32.CloseDesktop(desk)


def foreground():
    return gui.GetForegroundWindow()


def guard(hwnd):
    if not hwnd or hwnd != foreground() or not unlocked():
        raise ValueError("The active window changed. Please try again.")
    if any(win32api.GetAsyncKeyState(v) & 0x8000 for v in (16, 17, 18, 91, 92)):
        raise ValueError("Please release the modifier keys first.")


def keys(*codes):
    pressed = []
    try:
        for code in codes:
            vk = ord(code) if isinstance(code, str) else code
            win32api.keybd_event(vk, 0, 0, 0)
            pressed.append(vk)
    finally:
        for vk in reversed(pressed):
            win32api.keybd_event(vk, 0, wc.KEYEVENTF_KEYUP, 0)


class KeyInput(ctypes.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", ctypes.c_size_t),
    ]


class InputData(ctypes.Union):
    _fields_ = [
        ("key", KeyInput),
        ("padding", ctypes.c_byte * (32 if ctypes.sizeof(w.HANDLE) == 8 else 24)),
    ]


class Input(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("data", InputData)]


def type_text(text):
    # KEYEVENTF_UNICODE avoids overwriting the user's clipboard.
    if len(text) > 500 or any(ord(ch) < 32 for ch in text):
        raise ValueError("Please dictate a single line of up to 500 characters.")
    raw = text.encode("utf-16-le")
    events = []
    for offset in range(0, len(raw), 2):
        unit = int.from_bytes(raw[offset : offset + 2], "little")
        for flag in (4, 6):
            events.append(Input(1, InputData(key=KeyInput(0, unit, flag, 0, 0))))
    sent = user32.SendInput(
        len(events), (Input * len(events))(*events), ctypes.sizeof(Input)
    )
    if sent != len(events):
        raise ValueError("Windows blocked typing in this window.")


def confirm(text):
    # A physical response is required; the voice loop waits while this is open.
    return (
        user32.MessageBoxW(None, text, "J.A.R.V.I.S. • Confirm", 0x40000 | 0x100 | 0x24)
        == 6
    )


def is_terminal(hwnd):
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return psutil.Process(pid).name().lower() in {
        "windowsterminal.exe",
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "conhost.exe",
        "wezterm-gui.exe",
        "mintty.exe",
        "python.exe",
        "wsl.exe",
        "regedit.exe",
    } or gui.GetClassName(hwnd) in {
        "ConsoleWindowClass",
        "CASCADIA_HOSTING_WINDOW_CLASS",
    }


def volume(key):
    from pycaw.pycaw import AudioUtilities

    endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    if key in (
        "tat tieng",
        "tat am thanh",
        "tat loa",
        "bat tieng",
        "bat am thanh",
        "bat loa",
    ):
        mute = key.startswith("tat")
        endpoint.SetMute(int(mute), None)
        return "Muted." if mute else "Sound restored."
    kind, number = level(key, round(100 * endpoint.GetMasterVolumeLevelScalar()))
    if kind != "read":
        endpoint.SetMasterVolumeLevelScalar(number / 100, None)
    return f"Volume is at {number} percent."


def level(key, current):
    value = re.search(r"\d+", key)
    amount = int(value[0]) if value else 10
    if amount > 100:
        raise ValueError("Please choose a level between zero and one hundred.")
    if not value and not key.startswith(("tang ", "giam ")):
        return "read", current
    if " len " not in key and " xuong " not in key and " ve " not in key:
        if key.startswith("tang "):
            return "up", min(100, current + amount)
        if key.startswith("giam "):
            return "down", max(0, current - amount)
    return "set", amount


def start_app(name):
    if name in SITES or name in APPS:
        return False  # Existing OpenJarvis command handler.
    folders = {
        "documents": "Documents",
        "pictures": "Pictures",
        "videos": "Videos",
        "music": "Music",
        "home": "",
        "tai xuong": "Downloads",
        "downloads": "Downloads",
        "tai lieu": "Documents",
        "hinh anh": "Pictures",
        "anh": "Pictures",
        "desktop": "Desktop",
        "video": "Videos",
        "ca nhan": "",
        "nhac": "Music",
    }
    folder = name.removeprefix("thu muc ").removesuffix(" folder")
    if folder in folders:
        path = Path.home() / folders[folder]
        if path.is_dir():
            os.startfile(path)
            return True
    special = {
        "settings": "ms-settings:",
        "windows settings": "ms-settings:",
        "sound settings": "ms-settings:sound",
        "jarvis dashboard": "http://127.0.0.1:8765/",
        "cai dat": "ms-settings:",
        "cai dat windows": "ms-settings:",
        "cai dat am thanh": "ms-settings:sound",
        "bluetooth": "ms-settings:bluetooth",
        "wifi": "ms-settings:network-wifi",
        "wi-fi": "ms-settings:network-wifi",
        "camera": "microsoft.windows.camera:",
        "may anh": "microsoft.windows.camera:",
        "bang dieu khien jarvis": "http://127.0.0.1:8765/",
        "jarvis": "http://127.0.0.1:8765/",
    }
    if name in special:
        os.startfile(special[name])
        return True
    if name in ("trinh quan ly tac vu", "task manager", "paint", "ve"):
        app = "mspaint.exe" if name in ("paint", "ve") else "Taskmgr.exe"
        os.startfile(Path(os.environ["WINDIR"]) / "System32" / app)
        return True
    aliases = {
        "chrome": "google chrome",
        "crom": "google chrome",
        "edge": "microsoft edge",
        "trinh duyet": "microsoft edge",
        "word": "word",
        "power point": "powerpoint",
        "zalo": "zalo",
        "code": "visual studio code",
        "copilot": "microsoft copilot",
    }
    target = aliases.get(name, name)
    # Only exact, unambiguous Start menu names. No dictated file paths or shell commands.
    from win32com.client import Dispatch

    shell = Dispatch("WScript.Shell")
    matches = set()
    for folder_id in ("Programs", "AllUsersPrograms"):
        start = Path(shell.SpecialFolders(folder_id))
        for link in start.rglob("*.lnk"):
            if fold(link.stem) != target:
                continue
            shortcut = shell.CreateShortcut(str(link))
            path = Path(shortcut.TargetPath)
            if (
                not path.is_absolute()
                or path.suffix.lower() != ".exe"
                or not path.is_file()
            ):
                continue
            if path.stem.lower() in {
                "uninstall",
                "unins000",
                "powershell",
                "cmd",
                "pwsh",
                "wscript",
                "cscript",
                "mshta",
                "rundll32",
                "regedit",
                "msiexec",
                "shutdown",
            }:
                continue
            if any(x in target for x in ["uninstall", "setup", "go cai dat", "remove"]):
                continue
            matches.add(path)
    if len(matches) != 1:
        return False
    os.startfile(matches.pop())
    return True


SHORTCUTS = {
    "switch windows": (18, 9),
    "switch window": (18, 9),
    "switch apps": (18, 9),
    "show desktop": (91, "D"),
    "snap left": (91, 37),
    "snap right": (91, 39),
    "take a screenshot": (91, 16, "S"),
    "screenshot": (91, 16, "S"),
    "open start menu": (91,),
    "open a new tab": (17, "T"),
    "open new tab": (17, "T"),
    "new tab": (17, "T"),
    "switch tabs": (17, 9),
    "next tab": (17, 9),
    "previous tab": (17, 16, 9),
    "reopen closed tab": (17, 16, "T"),
    "restore tab": (17, 16, "T"),
    "refresh": (116,),
    "reload page": (116,),
    "go back": (18, 37),
    "go forward": (18, 39),
    "address bar": (17, "L"),
    "zoom in": (17, 187),
    "zoom out": (17, 189),
    "full screen": (122,),
    "select all": (17, "A"),
    "undo": (17, "Z"),
    "redo": (17, "Y"),
    "find on page": (17, "F"),
    "save file": (17, "S"),
    "save document": (17, "S"),
    "press tab": (9,),
    "press escape": (27,),
    "top of page": (17, 36),
    "bottom of page": (17, 35),
    "page down": (34,),
    "page up": (33,),
    "left arrow": (37,),
    "right arrow": (39,),
    "up arrow": (38,),
    "down arrow": (40,),
    "pause music": (179,),
    "play music": (179,),
    "resume music": (179,),
    "next track": (176,),
    "previous track": (177,),
    "chuyen cua so": (18, 9),
    "doi cua so": (18, 9),
    "chuyen ung dung": (18, 9),
    "hien man hinh chinh": (91, "D"),
    "ve desktop": (91, "D"),
    "hien desktop": (91, "D"),
    "chia trai": (91, 37),
    "chia phai": (91, 39),
    "chup man hinh": (91, 16, "S"),
    "mo menu start": (91,),
    "tab moi": (17, "T"),
    "mo tab moi": (17, "T"),
    "tab tiep theo": (17, 9),
    "chuyen tab": (17, 9),
    "tab truoc": (17, 16, 9),
    "khoi phuc tab": (17, 16, "T"),
    "tai lai": (116,),
    "tai lai trang": (116,),
    "lam moi": (116,),
    "quay lai": (18, 37),
    "tien toi": (18, 39),
    "thanh dia chi": (17, "L"),
    "phong to trang": (17, 187),
    "thu nho trang": (17, 189),
    "toan man hinh": (122,),
    "sao chep": (17, "C"),
    "copy": (17, "C"),
    "chon tat ca": (17, "A"),
    "hoan tac": (17, "Z"),
    "lam lai": (17, "Y"),
    "tim trong trang": (17, "F"),
    "luu tep": (17, "S"),
    "luu tai lieu": (17, "S"),
    "luu file": (17, "S"),
    "nhan tab": (9,),
    "tab": (9,),
    "nhan escape": (27,),
    "thoat": (27,),
    "nhan esc": (27,),
    "dau trang": (17, 36),
    "cuoi trang": (17, 35),
    "trang tiep": (34,),
    "trang truoc": (33,),
    "sang trai": (37,),
    "sang phai": (39,),
    "mui ten len": (38,),
    "mui ten xuong": (40,),
    "tam dung nhac": (179,),
    "phat nhac": (179,),
    "tiep tuc nhac": (179,),
    "bai tiep theo": (176,),
    "bai ke tiep": (176,),
    "bai truoc": (177,),
}
DIALOG_KEYS = {
    "close window": (18, 115),
    "close the window": (18, 115),
    "close tab": (17, "W"),
    "close the tab": (17, "W"),
    "paste": (17, "V"),
    "cut": (17, "X"),
    "delete": (46,),
    "press enter": (13,),
    "new line": (13,),
    "dong cua so": (18, 115),
    "dong ung dung": (18, 115),
    "dong tab": (17, "W"),
    "dan": (17, "V"),
    "dan van ban": (17, "V"),
    "cat": (17, "X"),
    "xoa": (46,),
    "nhan enter": (13,),
    "bam enter": (13,),
    "enter": (13,),
    "xuong dong": (13,),
}
WINDOWS = {
    "maximise window": wc.SW_MAXIMIZE,
    "maximize window": wc.SW_MAXIMIZE,
    "minimize window": wc.SW_MINIMIZE,
    "minimise window": wc.SW_MINIMIZE,
    "restore window": wc.SW_RESTORE,
    "phong to cua so": wc.SW_MAXIMIZE,
    "thu nho cua so": wc.SW_MINIMIZE,
    "khoi phuc cua so": wc.SW_RESTORE,
}
CLICKS = {
    "left click": 0,
    "right click": 1,
    "double click": 2,
    "right-click": 1,
    "left-click": 0,
    "double-click": 2,
    "nhap chuot": 0,
    "nhap chuot trai": 0,
    "bam chuot trai": 0,
    "click chuot": 0,
    "click": 0,
    "nhap chuot phai": 1,
    "bam chuot phai": 1,
    "chuot phai": 1,
    "nhap dup": 2,
    "nhap dup chuot": 2,
    "click dup": 2,
}


def english_action(key):
    """Map English voice commands to the same guarded desktop actions as keyboard shortcuts."""
    key = re.sub(r"^(minimi[sz]e|maximi[sz]e|restore|show|open|hide) the ", r"\1 ", key)
    key = key.removesuffix(" please").rstrip(",")
    if m := re.fullmatch(r"(mute|unmute)(?: sound| audio| speakers)?", key):
        return "tat tieng" if m[1] == "mute" else "bat tieng"
    if m := re.fullmatch(
        r"(?:(set|increase|raise|decrease|lower|check|turn up|turn down) )?(?:the )?(?:screen )?(volume|brightness)(?: (up|down))?(?: (to|by))?(?: (\d+) ?(?:%|percent)?)?",
        key,
    ):
        action = "am luong" if m[2] == "volume" else "do sang"
        if m[4] != "to":
            if m[1] in ("increase", "raise", "turn up") or m[3] == "up":
                action = "tang " + action
            if m[1] in ("decrease", "lower", "turn down") or m[3] == "down":
                action = "giam " + action
        return action + (" " + m[5] if m[5] else "")
    if m := re.fullmatch(
        r"(?:select |choose |move (?:the )?(?:mouse |pointer )?to )?cell (?:number )?(\d+)",
        key,
    ):
        return "chon o " + m[1]
    if m := re.fullmatch(
        r"move (?:the )?(?:mouse|pointer) to (?:screen|monitor) (\d+)", key
    ):
        return "di chuot sang man hinh " + m[1]
    if m := re.fullmatch(
        r"(move (?:the )?(?:mouse|pointer)|scroll) (left|right|up|down)(?: (?:by )?(\d+)(?: pixels?| steps?)?)?",
        key,
    ):
        return (
            ("cuon " if m[1] == "scroll" else "di chuot ")
            + {"left": "trai", "right": "phai", "up": "len", "down": "xuong"}[m[2]]
            + (" " + m[3] if m[3] else "")
        )
    if m := re.fullmatch(
        r"(lock|shut down|shutdown|restart)(?: (?:the |my )?(?:computer|pc|screen))?",
        key,
    ):
        return {
            "lock": "khoa may",
            "shut down": "tat may",
            "shutdown": "tat may",
            "restart": "khoi dong lai may",
        }[m[1]]
    return {
        "show grid": "hien luoi",
        "show mouse grid": "hien luoi",
        "hide grid": "an luoi",
        "hide mouse grid": "an luoi",
    }.get(key, key)


def normalize_numbers(s):
    # Reuse the Vietnamese number grammar without changing dictated text.
    return spoken_times(s + " phút").removesuffix(" phút")


def move(x, y):
    if not any(a <= x < c and b <= y < d for a, b, c, d in monitors()):
        raise ValueError("That position is outside the screen.")
    win32api.SetCursorPos((x, y))


class Desktop:
    def __init__(self):
        self.overlay = None

    def hide(self):
        if self.overlay and self.overlay.poll() is None:
            self.overlay.terminate()
        self.overlay = None

    def execute(self, text, hwnd, position, *, active=None):
        if not unlocked():
            return "The computer is locked."
        text = text.strip()
        s = re.sub(
            r"^(?:(?:hey|này) jarvis|jarvis|trợ lý ơi)[\s,.!]+",
            "",
            text,
            flags=re.IGNORECASE,
        )
        s = re.sub(r"^(?:please|hãy|làm ơn|giúp tôi)\s+", "", s, flags=re.IGNORECASE)
        plain = re.sub(r"\s*phần trăm$", "%", s.rstrip(" .!?,"), flags=re.IGNORECASE)
        key = fold(normalize_numbers(plain.rstrip("%"))) + (
            "%" if plain.endswith("%") else ""
        )
        key = re.sub(r"\s+", " ", key)
        if not key.startswith(("open ", "launch ", "start ", "type ", "dictate ")):
            key = english_numbers(key)
        key = english_action(key)
        key = re.sub(r"^tam luong (?=\d+%?$)", "am luong ", key)
        key = re.sub(r"^(?:chon|trot) o\s*(?=\d+$)", "chon o ", key)
        key = {
            "mo tham moi": "mo tab moi",
            "cot xuong": "cuon xuong",
            "thit luoi": "hien luoi",
        }.get(key, key)
        if re.fullmatch(
            r"(?:(?:dat|tang|giam|chinh|xem|kiem tra) )?am luong(?: (?:len|xuong|ve|la))?(?: \d+ ?%?)?|(?:tat|bat) (?:tieng|am thanh|loa)",
            key,
        ):
            return volume(key)
        if re.fullmatch(
            r"(?:(?:dat|tang|giam|chinh|xem) )?do sang(?: man hinh)?(?: (?:len|xuong|ve))?(?: \d+ ?%?)?",
            key,
        ):
            import screen_brightness_control as sbc

            current = sbc.get_brightness(display=0)[0]
            kind, value = level(key, current)
            if kind != "read":
                sbc.set_brightness(max(10, value), display=0)
            return f"Brightness is at {sbc.get_brightness(display=0)[0]} percent."
        if key in ("hien luoi", "bat luoi", "hien luoi chuot", "mo luoi chuot"):
            self.hide()
            self.overlay = subprocess.Popen(
                [sys.executable, str(ROOT / "grid.py"), str(os.getpid())],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return "Which cell, sir?"
        if key in ("an luoi", "tat luoi", "dong luoi"):
            self.hide()
            return "Grid hidden."
        if key in (
            "khoa may",
            "khoa man hinh",
            "tat may",
            "tat may tinh",
            "khoi dong lai may",
            "khoi dong lai may tinh",
        ):
            if (
                confirm(f"{s}?\nPlease save your work before continuing.")
                and unlocked()
                and (active is None or active())
            ):
                if key.startswith("khoa"):
                    user32.LockWorkStation()
                else:
                    subprocess.Popen(
                        [
                            str(Path(os.environ["WINDIR"]) / "System32/shutdown.exe"),
                            "/s" if key.startswith("tat may") else "/r",
                            "/t",
                            "0",
                        ],
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                return ""
            return "Cancelled."
        if m := re.fullmatch(
            r"(?:di chuot (?:den |toi )?|chon )?o (?:so )?(\d{1,3})", key
        ):
            guard(hwnd)
            self.hide()
            move(*cell(int(m[1]), monitors()))
            return "Pointer moved."
        if m := re.fullmatch(
            r"(?:di |dua )?chuot (?:sang )?man hinh (?:so )?(\d+)", key
        ):
            guard(hwnd)
            screens = monitors()
            idx = int(m[1]) - 1
            if not 0 <= idx < len(screens):
                return "Display not found."
            x, y, r, b = screens[idx]
            move((x + r) // 2, (y + b) // 2)
            return "Pointer moved."
        if m := re.fullmatch(
            r"(?:di |keo )?chuot (?:sang )?(trai|phai|len|xuong)(?: (\d+)(?: pixel| diem)?)?",
            key,
        ):
            guard(hwnd)
            dx, dy = {"trai": (-1, 0), "phai": (1, 0), "len": (0, -1), "xuong": (0, 1)}[
                m[1]
            ]
            n = min(4000, int(m[2] or 100))
            x, y = win32api.GetCursorPos()
            move(x + n * dx, y + n * dy)
            return "Pointer moved."
        if m := re.fullmatch(
            r"(?:cuon|lan)(?: chuot| trang)? (len|xuong)(?: (\d+)(?: nac)?)?", key
        ):
            guard(hwnd)
            amt = 120 * min(20, int(m[2] or 3))
            win32api.mouse_event(
                wc.MOUSEEVENTF_WHEEL, 0, 0, amt if m[1] == "len" else -amt
            )
            return "Scrolled."
        if key in CLICKS:
            guard(hwnd)
            if position != win32api.GetCursorPos():
                return "The pointer moved. Please try again."
            self.hide()
            kind = CLICKS[key]
            for _ in range(2 if kind == 2 else 1):
                win32api.mouse_event(8 if kind == 1 else 2, 0, 0, 0)
                win32api.mouse_event(16 if kind == 1 else 4, 0, 0, 0)
                time.sleep(0.05)
            return "Clicked."
        if key in WINDOWS:
            guard(hwnd)
            gui.ShowWindow(hwnd, WINDOWS[key])
            return "Window adjusted."
        if key in SHORTCUTS:
            guard(hwnd)
            keys(*SHORTCUTS[key])
            return "Done, sir."
        if key in DIALOG_KEYS:
            guard(hwnd)
            if not confirm(f"{s} in this window?\n{gui.GetWindowText(hwnd)[:100]}"):
                return "Cancelled."
            time.sleep(0.18)
            if active is not None and not active():
                return "Cancelled."
            guard(hwnd)
            keys(*DIALOG_KEYS[key])
            return "Done, sir."
        if m := re.match(
            r"^(?:type text|type|dictate|gõ văn bản|nhập văn bản|viết chữ|gõ)[: ,]+(.+)",
            s,
            flags=re.IGNORECASE,
        ):
            guard(hwnd)
            if is_terminal(hwnd):
                return "Dictation is disabled in terminals."
            if not confirm(
                "Type into " + gui.GetWindowText(hwnd)[:90] + "?\n\n" + m[1]
            ):
                return "Cancelled."
            time.sleep(0.18)
            if active is not None and not active():
                return "Cancelled."
            guard(hwnd)
            type_text(m[1])
            return "Text entered."
        m = re.fullmatch(
            r"(?:open|launch|start|mo|bat|khoi dong)(?: giup toi)? (.+?)(?: giup toi| len| nhe)?",
            key,
        )
        if m and start_app(m[1]):
            return "Opening it now, sir."
        if re.match(
            r"^(?:nhap chuot|di chuot|cuon |chon o |hien luoi|dong cua so|tat may|nhan phim|bam phim|go van ban|tang am luong|giam am luong)",
            key,
        ):
            return "No action taken. Please repeat the command."
        return None
