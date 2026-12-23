from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

APP_NAME = "USMarketClock"
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

AVAILABLE_SESSIONS: list[tuple[str, str]] = [
    ("ny", "New York (بورس آمریکا)"),
    ("london", "London (بورس لندن)"),
    ("tokyo", "Tokyo (بورس توکیو)"),
    ("cme", "CME Globex (فیوچرز)"),
]
DEFAULT_VISIBLE_SESSIONS: list[str] = [key for key, _ in AVAILABLE_SESSIONS]


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    appdata = os.getenv("APPDATA")
    base = Path(appdata) if appdata else Path.home()
    folder = base / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


SETTINGS_PATH = get_user_data_dir() / "settings.json"
CACHE_EVENTS_PATH = get_user_data_dir() / "events_cache.json"
SEED_EVENTS_PATH = get_base_dir() / "data" / "events.json"

THEMES: dict[str, dict[str, str]] = {
    "glass_dark": {
        "name": "شیشه‌ای تیره",
        "bg": "#111216",
        "border": "#3A3D45",
        "text": "#F2F4F8",
        "muted": "#9AA0AC",
        "track": "#23262E",
        "cursor": "#FFFFFF",
        "pill_bg": "#252933",
        "accent": "#10B981",
        "warn": "#F59E0B",
        "danger": "#EF4444",
    },
    "glass_light": {
        "name": "شیشه‌ای روشن",
        "bg": "#EEF2F7",
        "border": "#C5CDD8",
        "text": "#181C24",
        "muted": "#596273",
        "track": "#D4DCE6",
        "cursor": "#111827",
        "pill_bg": "#DCE3EE",
        "accent": "#059669",
        "warn": "#D97706",
        "danger": "#DC2626",
    },
    "midnight": {
        "name": "سرمه‌ای شب",
        "bg": "#0B1220",
        "border": "#243554",
        "text": "#E6EEF8",
        "muted": "#8AA0BF",
        "track": "#162238",
        "cursor": "#93C5FD",
        "pill_bg": "#1A2942",
        "accent": "#38BDF8",
        "warn": "#FBBF24",
        "danger": "#F87171",
    },
    "terminal": {
        "name": "ترمینال تریدر",
        "bg": "#0D110E",
        "border": "#223B2A",
        "text": "#D1FAE5",
        "muted": "#6EE7B7",
        "track": "#16241B",
        "cursor": "#34D399",
        "pill_bg": "#16291D",
        "accent": "#22C55E",
        "warn": "#F59E0B",
        "danger": "#EF4444",
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "timezone": "Asia/Tehran",  # یا "America/New_York"
    "theme": "glass_dark",
    "opacity": 88,              # 30..100
    "always_on_top": True,
    "show_extended": True,
    "visible_sessions": list(DEFAULT_VISIBLE_SESSIONS),
    "show_news_markers": True,
    "auto_start": False,
    "events_url": "",           # آدرس raw.githubusercontent.com فایل events.json خودت
    "proxy_url": "",            # اختیاری، مثل http://127.0.0.1:10809
    "refresh_minutes": 60,
    "pos_x": 120,
    "pos_y": 120,
}


def load_settings() -> dict[str, Any]:
    data = dict(DEFAULT_SETTINGS)
    data["visible_sessions"] = list(DEFAULT_VISIBLE_SESSIONS)
    loaded: dict[str, Any] = {}
    if SETTINGS_PATH.exists():
        try:
            raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                loaded = raw
                data.update(raw)
        except Exception:
            pass

    # انتقال تنظیم قدیمی show_global_sessions به ساختار جدید visible_sessions
    if "visible_sessions" not in loaded and "show_global_sessions" in loaded:
        data["visible_sessions"] = (
            list(DEFAULT_VISIBLE_SESSIONS)
            if loaded.get("show_global_sessions", True)
            else ["ny"]
        )

    raw_sessions = data.get("visible_sessions")
    if isinstance(raw_sessions, list):
        selected = {k for k in raw_sessions if isinstance(k, str)}
        cleaned = [k for k in DEFAULT_VISIBLE_SESSIONS if k in selected]
    else:
        cleaned = list(DEFAULT_VISIBLE_SESSIONS)
    data["visible_sessions"] = cleaned or ["ny"]
    data.pop("show_global_sessions", None)

    if data["theme"] not in THEMES:
        data["theme"] = "glass_dark"
    return data


def save_settings(settings: dict[str, Any]) -> None:
    SETTINGS_PATH.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def set_windows_autostart(enabled: bool) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "استارتاپ خودکار فقط روی ویندوز فعاله."
    try:
        import winreg

        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}"'
        else:
            py_exe = Path(sys.executable)
            pythonw = py_exe.with_name("pythonw.exe")
            runner = pythonw if pythonw.exists() else py_exe
            script = Path(__file__).resolve().parent.parent / "main.py"
            cmd = f'"{runner}" "{script}"'

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True, "تنظیم استارتاپ ذخیره شد."
    except Exception as exc:
        return False, f"خطا در ثبت استارتاپ ویندوز: {exc}"


# END OF config.py