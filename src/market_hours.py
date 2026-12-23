from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

TZ_NY = ZoneInfo("America/New_York")
TZ_TEHRAN = ZoneInfo("Asia/Tehran")
TZ_LONDON = ZoneInfo("Europe/London")
TZ_TOKYO = ZoneInfo("Asia/Tokyo")
DISPLAY_ZONES = {"Asia/Tehran": TZ_TEHRAN, "America/New_York": TZ_NY}


@dataclass
class SessionSegment:
    start_frac: float
    end_frac: float
    kind: str  # "pre" | "regular" | "after"


@dataclass
class SessionRow:
    key: str
    label: str
    color: str
    range_text: str
    segments: list[SessionSegment]
    is_active: bool
    note: str = ""


@dataclass
class AxisEvent:
    frac: float
    title: str
    impact: str
    tooltip: str


def _utc(d: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(d, t, tzinfo=tz).astimezone(timezone.utc)


def _clean_early_name(name: str) -> str:
    cleaned = name.replace("(تعطیلی زودهنگام)", "").replace("تعطیلی زودهنگام", "")
    return " ".join(cleaned.split()).strip(" -—:")


def _easter_sunday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(year, month, ((h + l - 7 * m + 114) % 31) + 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=((weekday - d.weekday()) % 7) + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    d = nxt - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: date, allow_prev_year_friday: bool = True) -> date | None:
    if d.weekday() == 5:
        return None if (not allow_prev_year_friday and d.month == 1 and d.day == 1) else d - timedelta(days=1)
    return d + timedelta(days=1) if d.weekday() == 6 else d


def _parse_overrides(overrides: list[dict[str, Any]] | None):
    closed: dict[date, str] = {}
    early: dict[date, tuple[str, time]] = {}
    for item in overrides or []:
        try:
            d, name, kind = date.fromisoformat(item["date"]), str(item.get("name", "رویداد ویژه")), str(item.get("type", ""))
            if kind == "closed":
                closed[d] = name
            elif kind == "early_close":
                hh, mm = str(item.get("close_et", "13:00")).split(":")
                early[d] = (name, time(int(hh), int(mm)))
        except Exception:
            continue
    return closed, early


def get_nyse_calendar_for_year(year: int, overrides: list[dict[str, Any]] | None = None):
    holidays: dict[date, str] = {}
    early_closes: dict[date, tuple[str, time]] = {}
    for d, name in (
        (_observed(date(year, 1, 1), False), "سال نو میلادی"),
        (_nth_weekday(year, 1, 0, 3), "روز مارتین لوتر کینگ"),
        (_nth_weekday(year, 2, 0, 3), "روز رؤسای جمهور"),
        (_easter_sunday(year) - timedelta(days=2), "جمعه نیک (Good Friday)"),
        (_last_weekday(year, 5, 0), "روز یادبود (Memorial Day)"),
        (_observed(date(year, 6, 19)), "Juneteenth"),
        (_observed(date(year, 7, 4)), "روز استقلال آمریکا"),
        (_nth_weekday(year, 9, 0, 1), "روز کارگر آمریکا"),
        (_nth_weekday(year, 11, 3, 4), "روز شکرگزاری"),
        (_observed(date(year, 12, 25)), "روز کریسمس"),
    ):
        if d:
            holidays[d] = name

    if date(year, 7, 4).weekday() in (1, 2, 3, 4):
        early_closes[date(year, 7, 3)] = ("قبل از روز استقلال", time(13, 0))
    early_closes[_nth_weekday(year, 11, 3, 4) + timedelta(days=1)] = ("بلک فرایدی", time(13, 0))
    if date(year, 12, 24).weekday() in (0, 1, 2, 3):
        early_closes[date(year, 12, 24)] = ("شب کریسمس", time(13, 0))

    ov_closed, ov_early = _parse_overrides(overrides)
    for d, name in ov_closed.items():
        if d.year == year:
            holidays[d] = name
            early_closes.pop(d, None)
    for d, info in ov_early.items():
        if d.year == year and d not in holidays:
            early_closes[d] = info
    return holidays, early_closes


def _day_schedule(d: date, overrides: list[dict[str, Any]] | None = None) -> tuple[bool, str, time | None]:
    if d.weekday() >= 5:
        return False, "آخر هفته", None
    holidays, early = get_nyse_calendar_for_year(d.year, overrides)
    if d in holidays:
        return False, holidays[d], None
    if d in early:
        return True, early[d][0], early[d][1]
    return True, "", time(16, 0)


def get_axis_window(now_utc: datetime, tz_name: str):
    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    start_hour = 9 if tz_name == "Asia/Tehran" else 0
    now_local = now_utc.astimezone(tz)
    anchor = datetime.combine(now_local.date(), time(start_hour, 0), tzinfo=tz)
    if now_local < anchor:
        anchor -= timedelta(days=1)
    ticks = [12, 18, 0, 6] if tz_name == "Asia/Tehran" else [3, 9, 15, 21]
    return anchor, anchor + timedelta(hours=24), start_hour, [f"{h:02d}:00" for h in ticks]


def _clip_to_window(s_utc: datetime, e_utc: datetime, ws: datetime, we: datetime):
    s, e = max(s_utc, ws), min(e_utc, we)
    return None if e <= s else ((s - ws).total_seconds() / 86400.0, (e - ws).total_seconds() / 86400.0)


def _fmt_range(s_utc: datetime, e_utc: datetime, tz: ZoneInfo) -> str:
    return f"{s_utc.astimezone(tz).strftime('%H:%M')} - {e_utc.astimezone(tz).strftime('%H:%M')}"


def _build_weekday_row(key, label, color, tz_zone, open_t, close_t, days, now_utc, ws, we, disp_tz) -> SessionRow:
    segs, rng, active = [], "بسته", False
    for d in days:
        if d.weekday() >= 5:
            continue
        s, e = _utc(d, open_t, tz_zone), _utc(d, close_t, tz_zone)
        active = active or (s <= now_utc < e)
        c = _clip_to_window(s, e, ws, we)
        if c:
            segs.append(SessionSegment(c[0], c[1], "regular"))
            rng = _fmt_range(s, e, disp_tz)
    if rng == "بسته":
        nxt = now_utc.astimezone(tz_zone).date()
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        rng = f"({_fmt_range(_utc(nxt, open_t, tz_zone), _utc(nxt, close_t, tz_zone), disp_tz)})"
    return SessionRow(key, label, color, rng, segs, active)


def build_sessions(
    now_utc: datetime,
    tz_name: str,
    show_extended: bool = True,
    visible_sessions: list[str] | None = None,
    overrides: list[dict[str, Any]] | None = None,
):
    valid_keys = ("ny", "london", "tokyo", "cme")
    if visible_sessions is None:
        selected = set(valid_keys)
    else:
        selected = {k for k in visible_sessions if k in valid_keys} or {"ny"}

    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    win_start_local, win_end_local, _, ticks = get_axis_window(now_utc, tz_name)
    ws, we = win_start_local.astimezone(timezone.utc), win_end_local.astimezone(timezone.utc)
    now_frac = (now_utc - ws).total_seconds() / 86400.0
    days = [win_start_local.date() + timedelta(days=i) for i in (-1, 0, 1)]
    rows: list[SessionRow] = []

    if "ny" in selected:
        ny_segs, ny_range, ny_active, ny_note = [], "بسته", False, ""
        for d in days:
            is_open, note, close_t = _day_schedule(d, overrides)
            if not is_open or close_t is None:
                if d == win_start_local.astimezone(TZ_NY).date() and note and note != "آخر هفته":
                    ny_note = f"تعطیل رسمی: {note}"
                continue
            pre_s, reg_s, reg_e = _utc(d, time(4, 0), TZ_NY), _utc(d, time(9, 30), TZ_NY), _utc(d, close_t, TZ_NY)
            aft_e = _utc(d, time(17, 0) if close_t < time(16, 0) else time(20, 0), TZ_NY)
            ny_active = ny_active or (reg_s <= now_utc < reg_e)
            c_reg = _clip_to_window(reg_s, reg_e, ws, we)
            if c_reg:
                ny_segs.append(SessionSegment(c_reg[0], c_reg[1], "regular"))
                ny_range = _fmt_range(reg_s, reg_e, tz)
                if close_t < time(16, 0):
                    label_note = _clean_early_name(note)
                    t_close = reg_e.astimezone(tz).strftime("%H:%M")
                    ny_note = (
                        f"تعطیلی زودهنگام ({label_note}) — \u2066{t_close}\u2069"
                        if label_note
                        else f"تعطیلی زودهنگام — \u2066{t_close}\u2069"
                    )
            if show_extended:
                for kind, s_t, e_t in (("pre", pre_s, reg_s), ("after", reg_e, aft_e)):
                    c_ext = _clip_to_window(s_t, e_t, ws, we)
                    if c_ext:
                        ny_segs.append(SessionSegment(c_ext[0], c_ext[1], kind))

        if ny_range == "بسته":
            for offset in range(1, 7):
                cand = now_utc.astimezone(TZ_NY).date() + timedelta(days=offset)
                ok, _, ct = _day_schedule(cand, overrides)
                if ok and ct:
                    ny_range = f"({_fmt_range(_utc(cand, time(9, 30), TZ_NY), _utc(cand, ct, TZ_NY), tz)})"
                    break
        rows.append(SessionRow("ny", "New York", "#10B981", ny_range, ny_segs, ny_active, ny_note))

    if "london" in selected:
        rows.append(_build_weekday_row("london", "London", "#3B82F6", TZ_LONDON, time(8, 0), time(16, 30), days, now_utc, ws, we, tz))

    if "tokyo" in selected:
        rows.append(_build_weekday_row("tokyo", "Tokyo", "#EA580C", TZ_TOKYO, time(9, 0), time(15, 30), days, now_utc, ws, we, tz))

    if "cme" in selected:
        cme_segs, cme_active = [], False
        for d in days:
            if d.weekday() < 5:
                hols, early = get_nyse_calendar_for_year(d.year, overrides)
                if d in hols and ("کریسمس" in hols[d] or "سال نو" in hols[d]):
                    continue
                s, e = _utc(d - timedelta(days=1), time(18, 0), TZ_NY), _utc(d, time(13, 15) if d in early else time(17, 0), TZ_NY)
                cme_active = cme_active or (s <= now_utc < e)
                c = _clip_to_window(s, e, ws, we)
                if c:
                    cme_segs.append(SessionSegment(c[0], c[1], "regular"))
        ref_d = win_start_local.date()
        rows.append(SessionRow("cme", "CME Globex", "#93C5FD", _fmt_range(_utc(ref_d, time(18, 0), TZ_NY), _utc(ref_d + timedelta(days=1), time(17, 0), TZ_NY), tz), cme_segs, cme_active))

    return rows, now_frac, ticks


def _fmt_countdown(delta: timedelta) -> str:
    h, m = divmod(max(0, int(delta.total_seconds() // 60)), 60)
    if h >= 24:
        days, rem_h = divmod(h, 24)
        return f"{days} روز و {rem_h} ساعت" if rem_h > 0 else f"{days} روز"
    if h > 0:
        return f"{h} ساعت و {m} دقیقه" if m > 0 else f"{h} ساعت"
    return f"{m} دقیقه"


def _upcoming_holiday_alert(ny_today: date, tz: ZoneInfo, overrides: list[dict[str, Any]] | None = None) -> str:
    for offset in (1, 2, 3):
        cand = ny_today + timedelta(days=offset)
        if cand.weekday() >= 5:
            continue
        hols, early = get_nyse_calendar_for_year(cand.year, overrides)
        when = "فردا" if offset == 1 else f"{offset} روز آینده"
        if cand in early:
            name, ct = early[cand]
            label_name = _clean_early_name(name)
            t_local = _utc(cand, ct, TZ_NY).astimezone(tz).strftime("%H:%M")
            suffix = f" — {label_name}" if label_name else ""
            return f"⚠ {when} (\u2066{cand.strftime('%Y/%m/%d')}\u2069): تعطیلی زودهنگام{suffix} (\u2066{t_local}\u2069)"
        if cand in hols:
            return f"⚠ {when} (\u2066{cand.strftime('%Y/%m/%d')}\u2069): تعطیل رسمی — {hols[cand]}"
    return ""


def get_market_status(now_utc: datetime, tz_name: str, overrides: list[dict[str, Any]] | None = None) -> dict[str, str]:
    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    ny_today = now_utc.astimezone(TZ_NY).date()
    is_open, note, close_t = _day_schedule(ny_today, overrides)
    if is_open and close_t is not None:
        pre_s, reg_s, reg_e = _utc(ny_today, time(4, 0), TZ_NY), _utc(ny_today, time(9, 30), TZ_NY), _utc(ny_today, close_t, TZ_NY)
        aft_e = _utc(ny_today, time(17, 0) if close_t < time(16, 0) else time(20, 0), TZ_NY)
        label_note = _clean_early_name(note)
        t_close = reg_e.astimezone(tz).strftime("%H:%M")
        suffix = f" — {label_note}" if label_note else ""
        today_alert = f"امروز تعطیلی زودهنگام{suffix} (\u2066{t_close}\u2069)" if close_t < time(16, 0) else ""
        if pre_s <= now_utc < reg_s:
            return {"text": f"پیش‌بازار | بازگشایی تا {_fmt_countdown(reg_s - now_utc)}", "level": "warn", "alert": today_alert or _upcoming_holiday_alert(ny_today, tz, overrides)}
        if reg_s <= now_utc < reg_e:
            return {"text": f"باز | بسته شدن تا {_fmt_countdown(reg_e - now_utc)}", "level": "open", "alert": today_alert or _upcoming_holiday_alert(ny_today, tz, overrides)}
        if reg_e <= now_utc < aft_e:
            return {"text": f"پس‌بازار | پایان تا {_fmt_countdown(aft_e - now_utc)}", "level": "warn", "alert": _upcoming_holiday_alert(ny_today, tz, overrides)}

    for offset in range(0, 11):
        cand = ny_today + timedelta(days=offset)
        ok, _, ct = _day_schedule(cand, overrides)
        if ok and ct is not None:
            reg_s = _utc(cand, time(9, 30), TZ_NY)
            if reg_s > now_utc:
                reason = f" ({note})" if not is_open and note else ""
                return {"text": f"بسته{reason} | بازگشایی تا {_fmt_countdown(reg_s - now_utc)}", "level": "closed", "alert": _upcoming_holiday_alert(ny_today, tz, overrides)}
    return {"text": "وضعیت نامشخص", "level": "closed", "alert": ""}


def get_events_for_window(now_utc: datetime, tz_name: str, events: list[dict[str, Any]]):
    win_start_local, win_end_local, _, _ = get_axis_window(now_utc, tz_name)
    ws, we = win_start_local.astimezone(timezone.utc), win_end_local.astimezone(timezone.utc)
    axis_events, next_event_text, nearest_dt = [], "", None
    for ev in events or []:
        raw_dt = str(ev.get("datetime_utc", "")).strip()
        if not raw_dt:
            continue
        try:
            dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            continue
        title, impact = str(ev.get("title", "رویداد اقتصادی")), str(ev.get("impact", "Medium"))
        forecast, previous = str(ev.get("forecast", "")).strip(), str(ev.get("previous", "")).strip()
        t_teh, t_ny = dt.astimezone(TZ_TEHRAN).strftime("%H:%M"), dt.astimezone(TZ_NY).strftime("%H:%M")
        extra = f"\nپیش‌بینی: {forecast or '-'} | قبلی: {previous or '-'}" if (forecast or previous) else ""
        if ws <= dt < we:
            axis_events.append(AxisEvent((dt - ws).total_seconds() / 86400.0, title, impact, f"{title} ({impact})\nتهران: {t_teh} | نیویورک: {t_ny}{extra}"))
        if dt >= now_utc and (nearest_dt is None or dt < nearest_dt):
            nearest_dt = dt
            show_t = t_teh if tz_name == "Asia/Tehran" else t_ny
            next_event_text = f"خبر بعدی: \u2066{title}\u2069 | \u2066{show_t}\u2069 ({_fmt_countdown(dt - now_utc)} دیگر)"
    return axis_events, next_event_text


# END OF market_hours.py