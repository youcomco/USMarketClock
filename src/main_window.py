from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .config import (
    DEFAULT_VISIBLE_SESSIONS,
    THEMES,
    load_settings,
    save_settings,
    set_windows_autostart,
)
from .events_client import EventsFetchWorker, load_local_events
from .market_hours import build_sessions, get_events_for_window, get_market_status
from .settings_dialog import SettingsDialog
from .timeline_widget import TimelineWidget


def _make_tray_icon(color_hex: str) -> QIcon:
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#111216"))
    p.setPen(QColor("#3A3D45"))
    p.drawRoundedRect(2, 2, 28, 28, 8, 8)
    p.setBrush(QColor(color_hex))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(9, 9, 14, 14)
    p.end()
    return QIcon(pix)


class MarketClockWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.settings: dict[str, Any] = load_settings()
        self.events_payload: dict[str, Any] = load_local_events()
        self._drag_pos: QPoint | None = None
        self._worker: EventsFetchWorker | None = None
        self._sync_status: str = "آماده (کش محلی)"

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(500)
        self.move(int(self.settings.get("pos_x", 120)), int(self.settings.get("pos_y", 120)))

        self._build_ui()
        self._build_tray()
        self._apply_styles()
        self.refresh_ui()

        # آپدیت لحظه‌ای خط زمان حال و شمارش معکوس هر ۱۵ ثانیه
        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self.refresh_ui)
        self._ui_timer.start(15_000)

        # همگام‌سازی خودکار فایل اخبار اقتصادی
        self._fetch_timer = QTimer(self)
        self._fetch_timer.timeout.connect(self.fetch_events_async)
        mins = max(10, int(self.settings.get("refresh_minutes", 60)))
        self._fetch_timer.start(mins * 60_000)
        QTimer.singleShot(1500, self.fetch_events_async)

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.settings.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(6)

        # هدر بالا (RTL برای متن فارسی)
        header = QHBoxLayout()
        header.setDirection(QHBoxLayout.Direction.RightToLeft)

        self.status_dot = QLabel("●")
        self.status_dot.setFixedWidth(14)
        self.status_lbl = QLabel("در حال بارگذاری...")
        self.status_lbl.setFont(QFont("Vazirmatn", 8, QFont.Weight.DemiBold))
        self.status_lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        self.tz_btn = QPushButton()
        self.tz_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tz_btn.clicked.connect(self.toggle_timezone)

        self.refresh_btn = QPushButton("↻")
        self.refresh_btn.setFixedWidth(26)
        self.refresh_btn.setToolTip("دریافت مجدد اخبار و تعطیلات")
        self.refresh_btn.clicked.connect(self.fetch_events_async)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedWidth(26)
        self.settings_btn.setToolTip("تنظیمات")
        self.settings_btn.clicked.connect(self.open_settings)

        self.hide_btn = QPushButton("—")
        self.hide_btn.setFixedWidth(26)
        self.hide_btn.setToolTip("مخفی کردن در سینی سیستم")
        self.hide_btn.clicked.connect(self.hide)

        header.addWidget(self.status_dot)
        header.addWidget(self.status_lbl, 1)
        header.addWidget(self.tz_btn)
        header.addWidget(self.refresh_btn)
        header.addWidget(self.settings_btn)
        header.addWidget(self.hide_btn)
        root.addLayout(header)

        # بوم اصلی تایم‌لاین
        self.timeline = TimelineWidget(self)
        root.addWidget(self.timeline)

        # نوار هشدار تعطیلات / تعطیلی زودهنگام
        self.alert_lbl = QLabel("")
        self.alert_lbl.setFont(QFont("Vazirmatn", 8))
        self.alert_lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.alert_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.alert_lbl.setWordWrap(True)
        self.alert_lbl.hide()
        root.addWidget(self.alert_lbl)

        # فوتر خبر بعدی + وضعیت سینک
        footer = QHBoxLayout()
        footer.setDirection(QHBoxLayout.Direction.RightToLeft)
        self.news_lbl = QLabel("")
        self.news_lbl.setFont(QFont("Vazirmatn", 8))
        self.news_lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.news_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.sync_lbl = QLabel(self._sync_status)
        self.sync_lbl.setFont(QFont("Vazirmatn", 8))
        self.sync_lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.sync_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        footer.addWidget(self.news_lbl, 1)
        footer.addWidget(self.sync_lbl)
        root.addLayout(footer)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(_make_tray_icon("#10B981"), self)
        menu = QMenu()
        menu.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        act_show = QAction("نمایش / مخفی کردن ویجت", self)
        act_show.triggered.connect(self._toggle_visible)

        act_tz = QAction("تغییر ساعت (تهران ↔ نیویورک)", self)
        act_tz.triggered.connect(self.toggle_timezone)

        act_settings = QAction("تنظیمات...", self)
        act_settings.triggered.connect(self.open_settings)

        act_quit = QAction("خروج کامل", self)
        act_quit.triggered.connect(QApplication.quit)

        menu.addAction(act_show)
        menu.addAction(act_tz)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.setToolTip("USMarketClock — ساعت بورس آمریکا")
        self.tray.activated.connect(
            lambda reason: self._toggle_visible()
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick
            else None
        )
        self.tray.show()

    def _toggle_visible(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    def _theme(self) -> dict[str, str]:
        return THEMES.get(self.settings.get("theme", "glass_dark"), THEMES["glass_dark"])

    def _apply_styles(self) -> None:
        t = self._theme()
        btn_style = (
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; "
            f"border: 1px solid {t['border']}; border-radius: 6px; padding: 2px 7px; "
            f"font-family: Vazirmatn; font-size: 8pt; }}"
            f"QPushButton:hover {{ border-color: {t['accent']}; }}"
        )
        for btn in (self.tz_btn, self.refresh_btn, self.settings_btn, self.hide_btn):
            btn.setStyleSheet(btn_style)
        self.status_lbl.setStyleSheet(f"color: {t['text']};")
        self.news_lbl.setStyleSheet(f"color: {t['muted']};")
        self.sync_lbl.setStyleSheet(f"color: {t['muted']};")
        self.alert_lbl.setStyleSheet(f"color: {t['warn']};")
        self.update()

    def paintEvent(self, _event) -> None:
        t = self._theme()
        alpha = int(max(30, min(100, int(self.settings.get("opacity", 88)))) * 2.55)
        bg = QColor(t["bg"])
        bg.setAlpha(alpha)
        border = QColor(t["border"])
        border.setAlpha(min(230, alpha + 30))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0.8, 0.8, self.width() - 1.6, self.height() - 1.6, 12, 12)
        painter.fillPath(path, bg)
        painter.setPen(border)
        painter.drawPath(path)

    def refresh_ui(self) -> None:
        now_utc = datetime.now(timezone.utc)
        tz_name = str(self.settings.get("timezone", "Asia/Tehran"))
        overrides = self.events_payload.get("holiday_overrides", [])
        events = self.events_payload.get("events", [])
        t = self._theme()

        self.tz_btn.setText("تهران" if tz_name == "Asia/Tehran" else "نیویورک")
        status = get_market_status(now_utc, tz_name, overrides)
        self.status_lbl.setText(status["text"])

        dot_hex = t["accent"] if status["level"] == "open" else (t["warn"] if status["level"] == "warn" else t["danger"])
        self.status_dot.setStyleSheet(f"color: {dot_hex};")
        self.tray.setIcon(_make_tray_icon(dot_hex))

        if status["alert"]:
            self.alert_lbl.setText(status["alert"])
            self.alert_lbl.show()
        else:
            self.alert_lbl.hide()

        visible_sessions = self.settings.get("visible_sessions", DEFAULT_VISIBLE_SESSIONS)
        rows, now_frac, ticks = build_sessions(
            now_utc=now_utc,
            tz_name=tz_name,
            show_extended=bool(self.settings.get("show_extended", True)),
            visible_sessions=visible_sessions,
            overrides=overrides,
        )
        axis_events, next_news = get_events_for_window(now_utc, tz_name, events)
        self.news_lbl.setText(next_news or "خبر مهم جدیدی در فایل محلی ثبت نشده")
        self.sync_lbl.setText(self._sync_status)

        self.timeline.update_data(
            rows=rows,
            now_frac=now_frac,
            ticks=ticks,
            events=axis_events,
            theme=t,
            show_events=bool(self.settings.get("show_news_markers", True)),
        )
        layout = self.layout()
        if layout is not None:
            layout.activate()
        self.adjustSize()
        self.update()

    def toggle_timezone(self) -> None:
        cur = self.settings.get("timezone", "Asia/Tehran")
        self.settings["timezone"] = "America/New_York" if cur == "Asia/Tehran" else "Asia/Tehran"
        save_settings(self.settings)
        self.refresh_ui()

    def fetch_events_async(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        url = str(self.settings.get("events_url", "")).strip()
        if not url:
            self._sync_status = "آفلاین"
            self.sync_lbl.setText(self._sync_status)
            return
        self._sync_status = "در حال دریافت..."
        self.sync_lbl.setText(self._sync_status)
        self._worker = EventsFetchWorker(url, str(self.settings.get("proxy_url", "")))
        self._worker.finished_ok.connect(self._on_fetch_ok)
        self._worker.failed.connect(self._on_fetch_err)
        self._worker.start()

    def _on_fetch_ok(self, payload: dict[str, Any], msg: str) -> None:
        self.events_payload = payload
        self._sync_status = msg
        self.refresh_ui()

    def _on_fetch_err(self, msg: str) -> None:
        self._sync_status = msg
        self.sync_lbl.setText(msg)

    def open_settings(self) -> None:
        backup = dict(self.settings)
        backup["visible_sessions"] = list(
            backup.get("visible_sessions", DEFAULT_VISIBLE_SESSIONS)
        )
        old_top = backup.get("always_on_top", True)
        old_start = backup.get("auto_start", False)
        dlg = SettingsDialog(self.settings, self)
        dlg.settings_changed.connect(self._on_settings_live)
        if dlg.exec():
            save_settings(self.settings)
            if self.settings.get("always_on_top", True) != old_top:
                self._apply_window_flags()
                self.show()
            if self.settings.get("auto_start", False) != old_start:
                set_windows_autostart(bool(self.settings["auto_start"]))
            self.fetch_events_async()
        else:
            self.settings = backup
            self._apply_styles()
            self.refresh_ui()

    def _on_settings_live(self, new_settings: dict[str, Any]) -> None:
        self.settings.update(new_settings)
        self._apply_styles()
        self.refresh_ui()

    # جابه‌جایی پنجره با درگ و ذخیره موقعیت
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag_pos is not None:
            self._drag_pos = None
            self.settings["pos_x"] = self.x()
            self.settings["pos_y"] = self.y()
            save_settings(self.settings)


# END OF main_window.py