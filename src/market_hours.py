from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

TZ_NY = ZoneInfo("America/New_York")
TZ_TEHRAN = ZoneInfo("Asia/Tehran")
TZ_LONDON = ZoneInfo("Europe/London")
TZ_TOKYO = ZoneInfo("Asia/Tokyo")

DISPLAY_ZONES = {
    "Asia/Tehran": TZ_TEHRAN,
    "America/New_York": TZ_NY,
}


@dataclass
class SessionSegment:
    start_frac: float  # 0.0 .. 1.0 روی محور ۲۴ ساعته
    end_frac: float
    kind: str          # "pre" | "regular" | "after"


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


def _easter_sunday(year: int) -> date:
    """الگوریتم گریگوری محاسبه عید پاک برای به دست آوردن Good Friday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    diff = (weekday - d.weekday()) % 7
    return d + timedelta(days=diff + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    d = nxt - timedelta(days=1)
    diff = (d.weekday() - weekday) % 7
    return d - timedelta(days=diff)


def _observed(d: date, allow_prev_year_friday: bool = True) -> date | None:
    if d.weekday() == 5:  # شنبه
        if not allow_prev_year_friday and d.month == 1 and d.day == 1:
            return None
        return d - timedelta(days=1)
    if d.weekday() == 6:  # یکشنبه
        return d + timedelta(days=1)
    return d


def _parse_overrides(overrides: list[dict[str, Any]] | None) -> tuple[dict[date, str], dict[date, tuple[str, time]]]:
    closed: dict[date, str] = {}
    early: dict[date, tuple[str, time]] = {}
    for item in overrides or []:
        try:
            d = date.fromisoformat(item["date"])
            name = str(item.get("name", "رویداد ویژه"))
            kind = str(item.get("type", ""))
            if kind == "closed":
                closed[d] = name
            elif kind == "early_close":
                hh, mm = str(item.get("close_et", "13:00")).split(":")
                early[d] = (name, time(int(hh), int(mm)))
        except Exception:
            continue
    return closed, early


def get_nyse_calendar_for_year(
    year: int, overrides: list[dict[str, Any]] | None = None
) -> tuple[dict[date, str], dict[date, tuple[str, time]]]:
    holidays: dict[date, str] = {}
    early_closes: dict[date, tuple[str, time]] = {}

    ny = _observed(date(year, 1, 1), allow_prev_year_friday=False)
    if ny:
        holidays[ny] = "سال نو میلادی"

    holidays[_nth_weekday(year, 1, 0, 3)] = "روز مارتین لوتر کینگ"
    holidays[_nth_weekday(year, 2, 0, 3)] = "روز رؤسای جمهور"
    holidays[_easter_sunday(year) - timedelta(days=2)] = "جمعه نیک (Good Friday)"
    holidays[_last_weekday(year, 5, 0)] = "روز یادبود (Memorial Day)"

    jt = _observed(date(year, 6, 19))
    if jt:
        holidays[jt] = "Juneteenth"

    ind = _observed(date(year, 7, 4))
    if ind:
        holidays[ind] = "روز استقلال آمریکا"

    holidays[_nth_weekday(year, 9, 0, 1)] = "روز کارگر آمریکا"
    thanksgiving = _nth_weekday(year, 11, 3, 4)
    holidays[thanksgiving] = "روز شکرگزاری"

    xmas = _observed(date(year, 12, 25))
    if xmas:
        holidays[xmas] = "روز کریسمس"

    # تعطیلی‌های زودهنگام (۱۳:۰۰ به وقت نیویورک)
    july4 = date(year, 7, 4)
    if july4.weekday() in (1, 2, 3, 4):
        early_closes[date(year, 7, 3)] = ("قبل از روز استقلال", time(13, 0))

    early_closes[thanksgiving + timedelta(days=1)] = ("بلک فرایدی", time(13, 0))

    xmas_eve = date(year, 12, 24)
    if xmas_eve.weekday() in (0, 1, 2, 3):
        early_closes[xmas_eve] = ("شب کریسمس", time(13, 0))

    ov_closed, ov_early = _parse_overrides(overrides)
    for d, name in ov_closed.items():
        if d.year == year:
            holidays[d] = name
            early_closes.pop(d, None)
    for d, info in ov_early.items():
        if d.year == year and d not in holidays:
            early_closes[d] = info

    return holidays, early_closes


def _day_schedule(
    d: date, overrides: list[dict[str, Any]] | None = None
) -> tuple[bool, str, time | None]:
    """برمی‌گرداند: (آیا باز است، دلیل/نام، ساعت بسته شدن ET)."""
    if d.weekday() >= 5:
        return False, "آخر هفته", None
    holidays, early = get_nyse_calendar_for_year(d.year, overrides)
    if d in holidays:
        return False, holidays[d], None
    if d in early:
        return True, early[d][0], early[d][1]
    return True, "", time(16, 0)


def get_axis_window(now_utc: datetime, tz_name: str) -> tuple[datetime, datetime, int, list[str]]:
    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    start_hour = 9 if tz_name == "Asia/Tehran" else 0
    now_local = now_utc.astimezone(tz)
    anchor = datetime.combine(now_local.date(), time(start_hour, 0), tzinfo=tz)
    if now_local < anchor:
        anchor -= timedelta(days=1)
    end = anchor + timedelta(hours=24)

    # برچسب‌های ساعت با فاصله ۶ ساعته دقیقاً مثل اسکرین‌شات
    tick_hours = [12, 18, 0, 6] if tz_name == "Asia/Tehran" else [3, 9, 15, 21]
    labels = [f"{h:02d}:00" for h in tick_hours]
    return anchor, end, start_hour, labels


def _clip_to_window(
    start_utc: datetime,
    end_utc: datetime,
    win_start_utc: datetime,
    win_end_utc: datetime,
) -> tuple[float, float] | None:
    s = max(start_utc, win_start_utc)
    e = min(end_utc, win_end_utc)
    if e <= s:
        return None
    total = 86400.0
    return (
        (s - win_start_utc).total_seconds() / total,
        (e - win_start_utc).total_seconds() / total,
    )


def _fmt_range(s_utc: datetime, e_utc: datetime, tz: ZoneInfo) -> str:
    return f"{s_utc.astimezone(tz).strftime('%H:%M')} - {e_utc.astimezone(tz).strftime('%H:%M')}"


def build_sessions(
    now_utc: datetime,
    tz_name: str,
    show_extended: bool = True,
    show_global: bool = True,
    overrides: list[dict[str, Any]] | None = None,
) -> tuple[list[SessionRow], float, list[str]]:
    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    win_start_local, win_end_local, _, tick_labels = get_axis_window(now_utc, tz_name)
    win_start_utc = win_start_local.astimezone(timezone.utc)
    win_end_utc = win_end_local.astimezone(timezone.utc)
    now_frac = (now_utc - win_start_utc).total_seconds() / 86400.0

    days = [win_start_local.date() - timedelta(days=1), win_start_local.date(), win_start_local.date() + timedelta(days=1)]

    # --- 1) New York (NYSE / NASDAQ) ---
    ny_segs: list[SessionSegment] = []
    ny_range = "بسته"
    ny_active = False
    ny_note = ""

    for d in days:
        is_open, note, close_t = _day_schedule(d, overrides)
        if not is_open or close_t is None:
            if d == win_start_local.astimezone(TZ_NY).date() and note and note != "آخر هفته":
                ny_note = f"تعطیل رسمی: {note}"
            continue

        pre_s = datetime.combine(d, time(4, 0), tzinfo=TZ_NY).astimezone(timezone.utc)
        reg_s = datetime.combine(d, time(9, 30), tzinfo=TZ_NY).astimezone(timezone.utc)
        reg_e = datetime.combine(d, close_t, tzinfo=TZ_NY).astimezone(timezone.utc)
        aft_end_t = time(17, 0) if close_t < time(16, 0) else time(20, 0)
        aft_e = datetime.combine(d, aft_end_t, tzinfo=TZ_NY).astimezone(timezone.utc)

        if reg_s <= now_utc < reg_e:
            ny_active = True

        clipped_reg = _clip_to_window(reg_s, reg_e, win_start_utc, win_end_utc)
        if clipped_reg:
            ny_segs.append(SessionSegment(clipped_reg[0], clipped_reg[1], "regular"))
            ny_range = _fmt_range(reg_s, reg_e, tz)
            if close_t < time(16, 0):
                ny_note = f"تعطیلی زودهنگام ({note}) — {reg_e.astimezone(tz).strftime('%H:%M')}"

        if show_extended:
            cp = _clip_to_window(pre_s, reg_s, win_start_utc, win_end_utc)
            if cp:
                ny_segs.append(SessionSegment(cp[0], cp[1], "pre"))
            ca = _clip_to_window(reg_e, aft_e, win_start_utc, win_end_utc)
            if ca:
                ny_segs.append(SessionSegment(ca[0], ca[1], "after"))

    if ny_range == "بسته":
        # نمایش ساعت بعدی به عنوان راهنما وقتی روز تعطیله
        for offset in range(1, 7):
            cand = now_utc.astimezone(TZ_NY).date() + timedelta(days=offset)
            ok, _, ct = _day_schedule(cand, overrides)
            if ok and ct:
                s = datetime.combine(cand, time(9, 30), tzinfo=TZ_NY).astimezone(timezone.utc)
                e = datetime.combine(cand, ct, tzinfo=TZ_NY).astimezone(timezone.utc)
                ny_range = f"({ _fmt_range(s, e, tz) })"
                break

    rows = [
        SessionRow(
            key="ny",
            label="New York",
            color="#10B981",
            range_text=ny_range,
            segments=ny_segs,
            is_active=ny_active,
            note=ny_note,
        )
    ]

    if not show_global:
        return rows, now_frac, tick_labels

    # --- 2) London (LSE) ---
    lon_segs: list[SessionSegment] = []
    lon_range = "بسته"
    lon_active = False
    for d in days:
        if d.weekday() >= 5:
            continue
        s = datetime.combine(d, time(8, 0), tzinfo=TZ_LONDON).astimezone(timezone.utc)
        e = datetime.combine(d, time(16, 30), tzinfo=TZ_LONDON).astimezone(timezone.utc)
        if s <= now_utc < e:
            lon_active = True
        c = _clip_to_window(s, e, win_start_utc, win_end_utc)
        if c:
            lon_segs.append(SessionSegment(c[0], c[1], "regular"))
            lon_range = _fmt_range(s, e, tz)
    if lon_range == "بسته":
        nxt = now_utc.astimezone(TZ_LONDON).date()
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        s = datetime.combine(nxt, time(8, 0), tzinfo=TZ_LONDON).astimezone(timezone.utc)
        e = datetime.combine(nxt, time(16, 30), tzinfo=TZ_LONDON).astimezone(timezone.utc)
        lon_range = f"({_fmt_range(s, e, tz)})"

    rows.append(SessionRow("london", "London", "#3B82F6", lon_range, lon_segs, lon_active))

    # --- 3) Tokyo (TSE - ساعات جدید 09:00 تا 15:30 JST) ---
    tok_segs: list[SessionSegment] = []
    tok_range = "بسته"
    tok_active = False
    for d in days:
        if d.weekday() >= 5:
            continue
        s = datetime.combine(d, time(9, 0), tzinfo=TZ_TOKYO).astimezone(timezone.utc)
        e = datetime.combine(d, time(15, 30), tzinfo=TZ_TOKYO).astimezone(timezone.utc)
        if s <= now_utc < e:
            tok_active = True
        c = _clip_to_window(s, e, win_start_utc, win_end_utc)
        if c:
            tok_segs.append(SessionSegment(c[0], c[1], "regular"))
            tok_range = _fmt_range(s, e, tz)
    if tok_range == "بسته":
        nxt = now_utc.astimezone(TZ_TOKYO).date()
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        s = datetime.combine(nxt, time(9, 0), tzinfo=TZ_TOKYO).astimezone(timezone.utc)
        e = datetime.combine(nxt, time(15, 30), tzinfo=TZ_TOKYO).astimezone(timezone.utc)
        tok_range = f"({_fmt_range(s, e, tz)})"

    rows.append(SessionRow("tokyo", "Tokyo", "#EA580C", tok_range, tok_segs, tok_active))

    # --- 4) CME Globex (فیوچرز شاخص‌های آمریکا: یکشنبه 18:00 تا جمعه 17:00 ET با توقف روزانه 17:00-18:00) ---
    cme_segs: list[SessionSegment] = []
    cme_active = False
    for d in days:
        # هر سشن Globex از روز قبل 18:00 ET شروع و روز d ساعت 17:00 ET تمام می‌شود
        if d.weekday() in (0, 1, 2, 3, 4):  # دوشنبه تا جمعه به وقت آمریکا
            hols, early = get_nyse_calendar_for_year(d.year, overrides)
            if d in hols and ("کریسمس" in hols[d] or "سال نو" in hols[d]):
                continue
            close_t = time(13, 15) if d in early else time(17, 0)
            s = datetime.combine(d - timedelta(days=1), time(18, 0), tzinfo=TZ_NY).astimezone(timezone.utc)
            e = datetime.combine(d, close_t, tzinfo=TZ_NY).astimezone(timezone.utc)
            if s <= now_utc < e:
                cme_active = True
            c = _clip_to_window(s, e, win_start_utc, win_end_utc)
            if c:
                cme_segs.append(SessionSegment(c[0], c[1], "regular"))

    ref_d = win_start_local.date()
    cme_s = datetime.combine(ref_d, time(18, 0), tzinfo=TZ_NY).astimezone(timezone.utc)
    cme_e = datetime.combine(ref_d + timedelta(days=1), time(17, 0), tzinfo=TZ_NY).astimezone(timezone.utc)
    rows.append(
        SessionRow(
            "cme",
            "CME Globex",
            "#93C5FD",
            _fmt_range(cme_s, cme_e, tz),
            cme_segs,
            cme_active,
        )
    )
    return rows, now_frac, tick_labels


def _fmt_countdown(delta: timedelta) -> str:
    mins = max(0, int(delta.total_seconds() // 60))
    h, m = divmod(mins, 60)
    if h >= 24:
        days, rem_h = divmod(h, 24)
        return f"{days} روز و {rem_h} ساعت"
    if h > 0:
        return f"{h} ساعت و {m} دقیقه"
    return f"{m} دقیقه"


def get_market_status(
    now_utc: datetime, tz_name: str, overrides: list[dict[str, Any]] | None = None
) -> dict[str, str]:
    tz = DISPLAY_ZONES.get(tz_name, TZ_TEHRAN)
    ny_today = now_utc.astimezone(TZ_NY).date()
    is_open, note, close_t = _day_schedule(ny_today, overrides)

    if is_open and close_t is not None:
        pre_s = datetime.combine(ny_today, time(4, 0), tzinfo=TZ_NY).astimezone(timezone.utc)
        reg_s = datetime.combine(ny_today, time(9, 30), tzinfo=TZ_NY).astimezone(timezone.utc)
        reg_e = datetime.combine(ny_today, close_t, tzinfo=TZ_NY).astimezone(timezone.utc)
        aft_end_t = time(17, 0) if close_t < time(16, 0) else time(20, 0)
        aft_e = datetime.combine(ny_today, aft_end_t, tzinfo=TZ_NY).astimezone(timezone.utc)

        if pre_s <= now_utc < reg_s:
            return {
                "text": f"پیش‌بازار | بازگشایی تا {_fmt_countdown(reg_s - now_utc)}",
                "level": "warn",
                "alert": f"تعطیلی زودهنگام امروز ({note}) — {reg_e.astimezone(tz).strftime('%H:%M')}" if close_t < time(16, 0) else "",
            }
        if reg_s <= now_utc < reg_e:
            return {
                "text": f"باز | بسته شدن تا {_fmt_countdown(reg_e - now_utc)}",
                "level": "open",
                "alert": f"امروز تعطیلی زودهنگام: {note} ({reg_e.astimezone(tz).strftime('%H:%M')})" if close_t < time(16, 0) else "",
            }
        if reg_e <= now_utc < aft_e:
            return {
                "text": f"پس‌بازار | پایان تا {_fmt_countdown(aft_e - now_utc)}",
                "level": "warn",
                "alert": _upcoming_holiday_alert(ny_today, tz, overrides),
            }

    # جستجوی بازگشایی بعدی تا ۱۰ روز آینده
    for offset in range(0, 11):
        cand = ny_today + timedelta(days=offset)
        ok, _, ct = _day_schedule(cand, overrides)
        if not ok or ct is None:
            continue
        reg_s = datetime.combine(cand, time(9, 30), tzinfo=TZ_NY).astimezone(timezone.utc)
        if reg_s > now_utc:
            reason = f" ({note})" if not is_open and note else ""
            return {
                "text": f"بسته{reason} | بازگشایی تا {_fmt_countdown(reg_s - now_utc)}",
                "level": "closed",
                "alert": _upcoming_holiday_alert(ny_today, tz, overrides),
            }
    return {"text": "وضعیت نامشخص", "level": "closed", "alert": ""}


def _upcoming_holiday_alert(
    ny_today: date, tz: ZoneInfo, overrides: list[dict[str, Any]] | None = None
) -> str:
    for offset in (1, 2, 3):
        cand = ny_today + timedelta(days=offset)
        if cand.weekday() >= 5:
            continue
        hols, early = get_nyse_calendar_for_year(cand.year, overrides)
        when = "فردا" if offset == 1 else f"{offset} روز آینده"
        if cand in early:
            name, ct = early[cand]
            t_local = datetime.combine(cand, ct, tzinfo=TZ_NY).astimezone(tz).strftime("%H:%M")
            return f"⚠ {when} ({cand.strftime('%Y/%m/%d')}): تعطیلی زودهنگام — {name} ({t_local})"
        if cand in hols:
            return f"⚠ {when} ({cand.strftime('%Y/%m/%d')}): تعطیل رسمی — {hols[cand]}"
    return ""


def get_events_for_window(
    now_utc: datetime, tz_name: str, events: list[dict[str, Any]]
) -> tuple[list[AxisEvent], str]:
    win_start_local, win_end_local, _, _ = get_axis_window(now_utc, tz_name)
    win_start_utc = win_start_local.astimezone(timezone.utc)
    win_end_utc = win_end_local.astimezone(timezone.utc)

    axis_events: list[AxisEvent] = []
    next_event_text = ""
    nearest_dt: datetime | None = None

    for ev in events or []:
        raw_dt = str(ev.get("datetime_utc", "")).strip()
        if not raw_dt:
            continue
        try:
            dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            continue
        title = str(ev.get("title", "رویداد اقتصادی"))
        impact = str(ev.get("impact", "Medium"))
        forecast = str(ev.get("forecast", "")).strip()
        previous = str(ev.get("previous", "")).strip()

        t_teh = dt.astimezone(TZ_TEHRAN).strftime("%H:%M")
        t_ny = dt.astimezone(TZ_NY).strftime("%H:%M")
        extra = ""
        if forecast or previous:
            extra = f"\nپیش‌بینی: {forecast or '-'} | قبلی: {previous or '-'}"
        tooltip = f"{title} ({impact})\nتهران: {t_teh} | نیویورک: {t_ny}{extra}"

        if win_start_utc <= dt < win_end_utc:
            frac = (dt - win_start_utc).total_seconds() / 86400.0
            axis_events.append(AxisEvent(frac, title, impact, tooltip))

        if dt >= now_utc and (nearest_dt is None or dt < nearest_dt):
            nearest_dt = dt
            show_t = t_teh if tz_name == "Asia/Tehran" else t_ny
            next_event_text = f"خبر بعدی: {title} ({show_t} — {_fmt_countdown(dt - now_utc)} دیگر)"

    return axis_events, next_event_text