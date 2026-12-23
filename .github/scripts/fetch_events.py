from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
OUT_PATH = Path("data/events.json")


def main() -> None:
    existing = {"holiday_overrides": [], "events": []}
    if OUT_PATH.exists():
        try:
            existing = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    req = urllib.request.Request(
        FEED_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; USMarketClockBot/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        # اگر سرور گیتهاب موقتاً بلاک یا 429 شد، دیتای قبلی رو خراب نمی‌کنیم
        print(f"[WARN] Feed fetch skipped: {exc}")
        sys.exit(0)

    events = []
    for item in raw:
        if item.get("country") != "USD":
            continue
        impact = str(item.get("impact", ""))
        if impact not in ("High", "Medium"):
            continue
        dt_raw = item.get("date")
        if not dt_raw:
            continue
        try:
            dt_utc = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            continue
        events.append(
            {
                "datetime_utc": dt_utc.isoformat(),
                "title": str(item.get("title", "")),
                "impact": impact,
                "forecast": str(item.get("forecast", "")),
                "previous": str(item.get("previous", "")),
            }
        )

    output = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "forexfactory_relay",
        "holiday_overrides": existing.get("holiday_overrides", []),
        "events": events,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Saved {len(events)} USD events.")


if __name__ == "__main__":
    main()