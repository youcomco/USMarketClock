from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QToolTip, QWidget

from .market_hours import AxisEvent, SessionRow


class TimelineWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # تایم‌لاین همیشه چپ‌به‌راست رسم می‌شود (مثل اسکرین‌شات)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setMouseTracking(True)
        self._rows: list[SessionRow] = []
        self._now_frac: float = 0.0
        self._ticks: list[str] = ["12:00", "18:00", "00:00", "06:00"]
        self._events: list[AxisEvent] = []
        self._theme: dict[str, str] = {}
        self._show_events: bool = True
        self._hitboxes: list[tuple[QRectF, str]] = []
        self.setMinimumHeight(130)

    def update_data(
        self,
        rows: list[SessionRow],
        now_frac: float,
        ticks: list[str],
        events: list[AxisEvent],
        theme: dict[str, str],
        show_events: bool,
    ) -> None:
        self._rows = rows
        self._now_frac = max(0.0, min(1.0, now_frac))
        self._ticks = ticks
        self._events = events
        self._theme = theme
        self._show_events = show_events
        row_h = 30
        self.setFixedHeight(28 + max(1, len(rows)) * row_h + 6)
        self.update()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        for rect, text in self._hitboxes:
            if rect.contains(pos):
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
                return
        QToolTip.hideText()
        super().mouseMoveEvent(event)

    def paintEvent(self, _event) -> None:
        if not self._theme:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._hitboxes.clear()

        w = self.width()
        left_pad = 112
        right_pad = 104
        bar_x = left_pad
        bar_w = max(80, w - left_pad - right_pad)
        header_h = 24
        row_h = 30

        text_color = QColor(self._theme["text"])
        muted_color = QColor(self._theme["muted"])
        track_color = QColor(self._theme["track"])
        cursor_color = QColor(self._theme["cursor"])

        # رسم برچسب‌های ساعت بالای نوار
        font_axis = QFont("Vazirmatn", 8)
        painter.setFont(font_axis)
        painter.setPen(muted_color)
        tick_fracs = [3 / 24, 9 / 24, 15 / 24, 21 / 24]
        for label, frac in zip(self._ticks, tick_fracs):
            cx = bar_x + frac * bar_w
            rect = QRectF(cx - 24, 2, 48, 18)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

        font_name = QFont("Vazirmatn", 9)
        font_range = QFont("Consolas", 9)

        for idx, row in enumerate(self._rows):
            cy = header_h + idx * row_h + row_h / 2
            track_h = 9
            track_rect = QRectF(bar_x, cy - track_h / 2, bar_w, track_h)

            # نقطه رنگی وضعیت کنار نام سشن
            dot_color = QColor(row.color)
            if not row.is_active:
                dot_color.setAlpha(155)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dot_color)
            painter.drawEllipse(QPointF(12, cy), 4.5, 4.5)

            # نام سشن
            painter.setFont(font_name)
            painter.setPen(text_color if row.is_active else muted_color)
            painter.drawText(
                QRectF(24, cy - 12, 82, 24),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                row.label,
            )

            # ترک زمینه
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(track_color)
            painter.drawRoundedRect(track_rect, 4.5, 4.5)

            # سگمنت‌های سشن (Pre / After نیمه‌شفاف، Regular پررنگ)
            for seg in row.segments:
                sx = bar_x + seg.start_frac * bar_w
                sw = max(2.0, (seg.end_frac - seg.start_frac) * bar_w)
                seg_color = QColor(row.color)
                if seg.kind in ("pre", "after"):
                    seg_color.setAlpha(85)
                    h = track_h - 2
                else:
                    seg_color.setAlpha(235)
                    h = track_h
                painter.setBrush(seg_color)
                painter.drawRoundedRect(QRectF(sx, cy - h / 2, sw, h), 4, 4)

            # Tooltip یادداشت تعطیلی / تعطیلی زودهنگام روی نام نیویورک
            if row.note:
                self._hitboxes.append((QRectF(0, cy - 13, left_pad, 26), row.note))

            # خط عمودی زمان حال روی هر ردیف
            now_x = bar_x + self._now_frac * bar_w
            pen = QPen(cursor_color, 1.4)
            painter.setPen(pen)
            painter.drawLine(QPointF(now_x, cy - 11), QPointF(now_x, cy + 11))

            # مارکرهای اخبار اقتصادی روی ردیف New York
            if row.key == "ny" and self._show_events:
                for ev in self._events:
                    ex = bar_x + ev.frac * bar_w
                    c = QColor("#EF4444" if ev.impact.lower() == "high" else "#F59E0B")
                    poly = QPolygonF(
                        [
                            QPointF(ex, cy - 10),
                            QPointF(ex + 4.5, cy - 5.5),
                            QPointF(ex, cy - 1),
                            QPointF(ex - 4.5, cy - 5.5),
                        ]
                    )
                    painter.setPen(QPen(QColor("#000000"), 0.8))
                    painter.setBrush(c)
                    painter.drawPolygon(poly)
                    self._hitboxes.append((QRectF(ex - 7, cy - 13, 14, 15), ev.tooltip))

            # بازه ساعتی سمت راست
            painter.setFont(font_range)
            painter.setPen(muted_color if not row.is_active else text_color)
            painter.drawText(
                QRectF(w - right_pad + 8, cy - 12, right_pad - 12, 24),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                row.range_text,
            )