from __future__ import annotations

import json
from typing import Any

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from .config import CACHE_EVENTS_PATH, SEED_EVENTS_PATH


def load_local_events() -> dict[str, Any]:
    for path in (CACHE_EVENTS_PATH, SEED_EVENTS_PATH):
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
    return {"updated_at": "", "holiday_overrides": [], "events": []}


class EventsFetchWorker(QThread):
    finished_ok = pyqtSignal(dict, str)
    failed = pyqtSignal(str)

    def __init__(self, url: str, proxy_url: str = "") -> None:
        super().__init__()
        self.url = url.strip()
        self.proxy_url = proxy_url.strip()

    def run(self) -> None:
        if not self.url:
            self.failed.emit("آدرس فید تنظیم نشده — حالت آفلاین فعال است.")
            return
        try:
            proxies = (
                {"http": self.proxy_url, "https": self.proxy_url}
                if self.proxy_url
                else None
            )
            resp = requests.get(
                self.url,
                timeout=8,
                headers={"User-Agent": "USMarketClock/1.0"},
                proxies=proxies,
            )
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict):
                raise ValueError("ساختار JSON نامعتبر است.")

            payload.setdefault("holiday_overrides", [])
            payload.setdefault("events", [])
            CACHE_EVENTS_PATH.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            raw_ts = str(payload.get("updated_at", ""))
            stamp = raw_ts[5:16].replace("T", " ") if len(raw_ts) >= 16 else raw_ts
            self.finished_ok.emit(payload, f"آپدیت: \u2066{stamp} UTC\u2069")
        except Exception as exc:
            self.failed.emit(f"آفلاین (کش محلی) — خطا: {type(exc).__name__}")