import logging
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import webbrowser
from datetime import datetime, timedelta
from urllib.parse import quote_plus

import httpx
import psutil
import pynvml as nv

logger = logging.getLogger(__name__)

SITES = {
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "gmail": "https://mail.google.com/",
    "github": "https://github.com/",
    "spotify": "https://open.spotify.com/",
    "facebook": "https://www.facebook.com/",
}
APPS = {
    "may tinh": "calc.exe",
    "calculator": "calc.exe",
    "notepad": "notepad.exe",
    "so tay": "notepad.exe",
    "explorer": "explorer.exe",
    "thu muc": "explorer.exe",
    "file explorer": "explorer.exe",
    "vscode": "vscode://",
    "vs code": "vscode://",
}

_NUMBERS = dict(
    enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ]
    )
)
_NUMBERS.update(
    {
        10 * i: word
        for i, word in enumerate(
            [
                "twenty",
                "thirty",
                "forty",
                "fifty",
                "sixty",
                "seventy",
                "eighty",
                "ninety",
            ],
            2,
        )
    }
)
_ENGLISH = {word: n for n, word in _NUMBERS.items()}
_NUMBER = re.compile(
    r"\b(?:one hundred|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ -](?:one|two|three|four|five|six|seven|eight|nine)|"
    + "|".join(_ENGLISH)
    + r")\b",
    re.IGNORECASE,
)


def english_numbers(text):
    def convert(m):
        words = m[0].lower().replace("-", " ").split()
        return (
            "100"
            if words == ["one", "hundred"]
            else str(sum(_ENGLISH[w] for w in words))
        )

    return _NUMBER.sub(convert, text)


def english_reminder(text, now):
    # Only normalise the time expression so a note like "read chapter two" survives.
    relative = re.search(
        r"\bin\s+([\w-]+(?: \w+)?)\s+(second|minute|hour|day)s?\b", text, re.IGNORECASE
    )
    if relative:
        amount = english_numbers(relative[1].lower())
        if amount in ("a", "an"):
            amount = "1"
        if not re.fullmatch(r"\d{1,5}", amount) or not int(amount):
            return None
        due = now + timedelta(**{relative[2].lower() + "s": int(amount)})
        match = relative
    else:
        match = re.search(
            r"\bat\s+(\d{1,2}|[a-z]+)(?::(\d{2}))?(?:\s*([ap])\.?m\.?)?(?![:\w])",
            text,
            re.IGNORECASE,
        )
        if not match:
            return None
        hour = english_numbers(match[1])
        if not hour.isdigit():
            return None
        hour, minute = int(hour), int(match[2] or 0)
        if match[3]:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + 12 * (match[3].lower() == "p")
        if hour > 23 or minute > 59:
            return None
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if re.search(r"\btomorrow\b", text, re.IGNORECASE) or (
            due <= now and not re.search(r"\btoday\b", text, re.IGNORECASE)
        ):
            due += timedelta(days=1)
    label = text[: match.start()] + " " + text[match.end() :]
    label = re.sub(r"\b(?:tomorrow|today)\b", "", label, flags=re.IGNORECASE)
    label = re.sub(
        r"^to\s+", "", " ".join(label.split()).strip(" ,.-"), flags=re.IGNORECASE
    )
    return (label, due) if label and due > now else None


def fold(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
        if unicodedata.category(c) != "Mn"
    )


_sample = {}
_sample_lock = threading.Lock()


def stats():
    # psutil's first non-blocking sample in a new worker thread is always 0.
    # Share one short measurement across the dashboard and spoken reports.
    with _sample_lock:
        if time.monotonic() - _sample.get("at", -10) > 3.5:
            _sample.update(data=measure(), at=time.monotonic())
        return _sample["data"]


def measure():
    mem = psutil.virtual_memory()
    bat = psutil.sensors_battery()
    disk = shutil.disk_usage(".")
    gpu = None
    try:
        nv.nvmlInit()
        try:
            gpu = nv.nvmlDeviceGetUtilizationRates(nv.nvmlDeviceGetHandleByIndex(0)).gpu
        finally:
            nv.nvmlShutdown()
    except (nv.NVMLError, OSError):
        logger.debug("No NVIDIA telemetry available")
    return {
        "cpu": psutil.cpu_percent(interval=0.2),
        "ram": mem.percent,
        "gb": round(mem.total / 2**30, 1),
        "disk": round(disk.free / 2**30, 1),
        "gpu": gpu,
        "battery": round(bat.percent) if bat else None,
        "uptime": int(time.time() - psutil.boot_time()),
    }


def spoken_times(s):
    digits = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
    values = {v: i for i, v in enumerate(digits)}
    values.update({"mốt": 1, "tư": 4, "lăm": 5})
    unit = "|".join(values)

    def number(m):
        words = m[0].lower().split()
        if "mười" in words:
            return str(10 + (values[words[-1]] if len(words) > 1 else 0))
        if "mươi" in words:
            return str(
                10 * values[words[0]] + (values[words[-1]] if len(words) > 2 else 0)
            )
        return str(values[words[0]])

    pattern = rf"\b(?:(?:mười|(?:{unit}) mươi)(?: (?:{unit}))?|(?:{unit}))(?=\s+(?:giây|phút|giờ|ngày)\b)"
    return re.sub(pattern, number, s, flags=re.IGNORECASE)


def parse_reminder(s, now):
    s = spoken_times(s)
    # Match against folded text while keeping the original spelling for display.
    key = fold(s)
    match = re.search(
        r"\b(?:sau\s+(\d{1,5})\s*(giay|phut|gio|ngay)|(\d{1,5})\s*(giay|phut|gio|ngay) (?:nua|sau))\b",
        key,
    )
    if match:
        due = now + timedelta(
            seconds=int(match[1] or match[3])
            * {"giay": 1, "phut": 60, "gio": 3600, "ngay": 86400}[match[2] or match[4]]
        )
    else:
        match = re.search(
            r"\b(?:(?:vao )?luc\s+)?(\d{1,2})\s*(?:gio|h|:)(?:\s*(\d{1,2}|ruoi)(?:\s*phut)?)?(?:\s*(sang|chieu|toi|trua))?\b",
            key,
        )
        if not match:
            return None
        hour, minute = int(match[1]), 30 if match[2] == "ruoi" else int(match[2] or 0)
        if match[3] in ("chieu", "toi", "trua") and hour < 12:
            hour += 12
        if hour > 23 or minute > 59:
            return None
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if re.search(r"\bmai\b", key) or (due <= now and "hom nay" not in key):
            due += timedelta(days=1)
    label = (s[: match.start()] + " " + s[match.end() :]).strip(" ,.-")
    label = re.sub(
        r"\b(?:(?:ngày )?mai|hôm nay)\b", "", label, flags=re.IGNORECASE
    ).strip(" ,.-")
    label = " ".join(label.split())
    if not label or due <= now:
        return None
    return label, due


def weather(city):
    with httpx.Client(timeout=8) as client:
        rows = (
            client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "en"},
            )
            .raise_for_status()
            .json()
            .get("results")
        )
        if not rows:
            return "I could not find that location. Please specify a city."
        x = rows[0]
        data = (
            client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": x["latitude"],
                    "longitude": x["longitude"],
                    "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                    "daily": "precipitation_probability_max,temperature_2m_max,temperature_2m_min",
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
            .raise_for_status()
            .json()
        )
    c, d = data["current"], data["daily"]
    sky = next(
        name
        for n, name in [
            (0, "clear skies"),
            (2, "partly cloudy"),
            (3, "overcast"),
            (48, "foggy"),
            (57, "drizzle"),
            (67, "rain"),
            (77, "snow"),
            (82, "showers"),
            (86, "snow showers"),
            (100, "thunderstorms"),
        ]
        if c["weather_code"] <= n
    )
    return (
        f"{x['name']} · {x.get('country', '')} — {c['temperature_2m']}°C, {sky}. "
        f"Humidity {c['relative_humidity_2m']}%, wind {c['wind_speed_10m']} km/h.\n"
        f"Today, from {d['temperature_2m_min'][0]} to {d['temperature_2m_max'][0]}°C. "
        f"Peak chance of rain {d['precipitation_probability_max'][0]}%.\nSource https://open-meteo.com/"
    )


def search(query):
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    try:
        hits = DDGS(timeout=9).text(
            query, region="uk-en", backend="yahoo,google", max_results=6
        )
        hits = [
            h for h in hits if h.get("href", "").startswith(("https://", "http://"))
        ][:4]
        if hits:
            return "\n\n".join(
                f"{i}. {hit['title']}\n{hit['body'][:210]}\n{hit['href']}"
                for i, hit in enumerate(hits, 1)
            )
    except (DDGSException, KeyError, ValueError, OSError):
        logger.debug("No web results")
    return "Search is unavailable. Try https://www.google.com/search?q=" + quote_plus(
        query
    )


def command(text, save, items):
    now = datetime.now()
    s = re.sub(
        r"^(?:(?:(?:(?:hey|chào|này) )?jarvis(?: ơi)?|trợ lý ơi)[ ,.!]+)?(?:(?:please|hãy|giúp tôi|làm ơn) )?",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    key = fold(s).rstrip("?!., ")
    if key in (
        "what time is it",
        "what's the time",
        "what is the time",
        "what's the date",
        "what is the date",
        "what day is it",
        "what's today's date",
        "what time is it now",
        "tell me the time",
        "time",
        "date",
        "may gio roi",
        "may gio",
        "bay gio la may gio",
        "bay gio la may gio roi",
        "bay gio may gio roi",
        "hom nay la ngay may",
        "hom nay thu may",
        "ngay gio",
        "xem gio",
    ):
        return f"It is {now:%H:%M} on {now:%A, %d %B %Y}, sir."
    if key in (
        "system status",
        "check system status",
        "system report",
        "check the system",
        "run diagnostics",
        "system diagnostics",
        "trang thai he thong",
        "kiem tra he thong",
        "tinh trang may",
        "kiem tra may",
        "thong tin he thong",
    ):
        a = stats()
        return f"CPU {a['cpu']}%, RAM {a['ram']}% of {a['gb']} GB. {a['disk']} GB free on disk. Uptime is {a['uptime'] // 3600} hours and {(a['uptime'] // 60) % 60} minutes."
    if key in (
        "notes",
        "show notes",
        "show my notes",
        "read my notes",
        "read notes",
        "list notes",
        "reminders",
        "show reminders",
        "show my reminders",
        "list reminders",
        "read my reminders",
        "today's reminders",
        "xem ghi chu",
        "ghi chu",
        "doc ghi chu",
        "xem nhac viec",
        "nhac viec",
        "lich hom nay",
    ):
        notes = "ghi chu" in key or "notes" in key
        entries = [x for x in items() if bool(x["due"]) != notes]
        if key in ("lich hom nay", "today's reminders"):
            entries = [
                x
                for x in entries
                if datetime.fromtimestamp(x["due"]).date() == now.date()
            ]
        return (
            "\n".join(
                "• "
                + (
                    ""
                    if notes
                    else datetime.fromtimestamp(x["due"]).strftime("%H:%M %d/%m — ")
                )
                + x["body"]
                for x in entries
            )
            or "The list is empty, sir."
        )
    if m := re.match(
        r"(?:take a note|make a note|save a note|remember that|remember|note|ghi chu|luu ghi chu|ghi nho|hay nho|nho giup toi|ghi lai|luu y)[: ,]+",
        key,
    ):
        label = s[m.end() :].strip()
        if label:
            save(label, None)
            return "Note saved, sir. “" + label + "”."
    if m := re.match(
        r"^(?:remind me|set a reminder|nhac(?: viec| nho)?(?: cho)?(?: toi|minh|ta)?|(?:nhap|nhat) toi(?=[, ].*(?:sau \d+|luc \d+))|dat lich nhac|dat loi nhac)[: ,]+",
        key,
    ):
        parse = (
            english_reminder
            if key.startswith(("remind me", "set a reminder"))
            else parse_reminder
        )
        parsed = parse(s[m.end() :].rstrip(".!?"), now)
        if not parsed:
            return "Please include a time and a task. Try “Remind me to stretch in twenty minutes”."
        label, due = parsed
        save(label, int(due.timestamp()))
        return f"I will remind you at {due:%H:%M:%S on %d %B} to {label}."
    if re.search(
        r"\b(?:remind me|set a reminder|nhac toi|bao thuc|hen gio|dat lich|loi nhac)\b",
        key,
    ):
        return "No reminder set. Try “Remind me to call home at 3 PM”."
    if m := re.match(
        r"(?:(?:what(?:'s| is) )?(?:the )?weather(?: like)?(?: in| for)?|(?:xem )?thoi tiet(?: hom nay)?(?: tai| o)?)\s+",
        key,
    ):
        city = re.sub(
            r"\s+(?:today|hôm nay)$",
            "",
            s[m.end() :].strip(" ?.!,"),
            flags=re.IGNORECASE,
        )
        try:
            return weather(city)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
            return "I could not reach the weather service. Please try again later."
    if key in (
        "weather",
        "what is the weather",
        "what's the weather",
        "thoi tiet",
        "xem thoi tiet",
        "thoi tiet hom nay",
    ):
        return "Please specify a city. Try “Weather in London”."
    if m := re.match(
        r"(?:search the web for|search for|search|tim tren mang|tim kiem|tra cuu web|tim tren google|tim web|tim google)[: ,]+",
        key,
    ):
        return search(s[m.end() :])
    if m := re.fullmatch(
        r"(?:open|launch|start|mo|bat|khoi dong)(?: giup toi)? (.+?)(?: giup toi| len| nhe)?",
        key,
    ):
        name = m[1]
        if name in SITES:
            webbrowser.open(SITES[name])
        elif name in APPS:
            import os

            if APPS[name].endswith(".exe"):
                subprocess.Popen(
                    [
                        os.path.join(
                            os.environ["WINDIR"],
                            ""
                            if name in ("explorer", "thu muc", "file explorer")
                            else "System32",
                            APPS[name],
                        )
                    ]
                )
            else:
                os.startfile(APPS[name])
        else:
            return "I can open Calculator, Notepad, Explorer, VS Code, YouTube, Google, Gmail, GitHub, Spotify or Facebook."
        return f"Opening {s[m.start(1) : m.end(1)]}."
    return None
