from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from .config import THEMES


class SettingsDialog(QDialog):
    settings_changed = pyqtSignal(dict)

    def __init__(self, settings: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("تنظیمات ویجت بازار آمریکا")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumWidth(390)
        self._settings = dict(settings)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.theme_combo = QComboBox()
        for key, info in THEMES.items():
            self.theme_combo.addItem(info["name"], key)
        idx = self.theme_combo.findData(self._settings["theme"])
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)

        self.tz_combo = QComboBox()
        self.tz_combo.addItem("تهران (UTC+3:30)", "Asia/Tehran")
        self.tz_combo.addItem("نیویورک (ET / DST خودکار)", "America/New_York")
        tz_idx = self.tz_combo.findData(self._settings["timezone"])
        if tz_idx >= 0:
            self.tz_combo.setCurrentIndex(tz_idx)

        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(int(self._settings["opacity"]))
        self.opacity_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(
            lambda v: self.opacity_lbl.setText(f"{v}%")
        )
        op_row.addWidget(self.opacity_slider)
        op_row.addWidget(self.opacity_lbl)

        self.chk_top = QCheckBox("همیشه بالای بقیه پنجره‌ها (Always on top)")
        self.chk_top.setChecked(bool(self._settings["always_on_top"]))

        self.chk_ext = QCheckBox("نمایش Pre-Market و After-Hours آمریکا")
        self.chk_ext.setChecked(bool(self._settings["show_extended"]))

        self.chk_global = QCheckBox("نمایش لندن، توکیو و CME Globex")
        self.chk_global.setChecked(bool(self._settings["show_global_sessions"]))

        self.chk_news = QCheckBox("نمایش مارکر اخبار اقتصادی روی نوار نیویورک")
        self.chk_news.setChecked(bool(self._settings["show_news_markers"]))

        self.chk_start = QCheckBox("اجرای خودکار هنگام بالا آمدن ویندوز")
        self.chk_start.setChecked(bool(self._settings["auto_start"]))

        self.url_edit = QLineEdit(str(self._settings.get("events_url", "")))
        self.url_edit.setPlaceholderText(
            "https://raw.githubusercontent.com/youcomco/USMarketClock/main/data/events.json"
        )
        self.url_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        self.proxy_edit = QLineEdit(str(self._settings.get("proxy_url", "")))
        self.proxy_edit.setPlaceholderText("اختیاری: http://127.0.0.1:10809")
        self.proxy_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        form.addRow("تم ظاهری:", self.theme_combo)
        form.addRow("ساعت پیش‌فرض:", self.tz_combo)
        form.addRow("شفافیت شیشه‌ای:", op_row)
        form.addRow("", self.chk_top)
        form.addRow("", self.chk_ext)
        form.addRow("", self.chk_global)
        form.addRow("", self.chk_news)
        form.addRow("", self.chk_start)
        form.addRow("لینک JSON گیتهاب:", self.url_edit)
        form.addRow("پروکسی (اختیاری):", self.proxy_edit)
        layout.addLayout(form)

        # پیش‌نمایش زنده هنگام تغییر تم یا شفافیت
        for sig in (
            self.theme_combo.currentIndexChanged,
            self.tz_combo.currentIndexChanged,
            self.opacity_slider.valueChanged,
            self.chk_ext.toggled,
            self.chk_global.toggled,
            self.chk_news.toggled,
        ):
            sig.connect(self._emit_live)

        btns = QHBoxLayout()
        save_btn = QPushButton("ذخیره و بستن")
        cancel_btn = QPushButton("بستن")
        save_btn.clicked.connect(self._save_and_close)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(save_btn)
        btns.addWidget(cancel_btn)
        layout.addLayout(btns)

    def _collect(self) -> dict[str, Any]:
        return {
            **self._settings,
            "theme": self.theme_combo.currentData(),
            "timezone": self.tz_combo.currentData(),
            "opacity": self.opacity_slider.value(),
            "always_on_top": self.chk_top.isChecked(),
            "show_extended": self.chk_ext.isChecked(),
            "show_global_sessions": self.chk_global.isChecked(),
            "show_news_markers": self.chk_news.isChecked(),
            "auto_start": self.chk_start.isChecked(),
            "events_url": self.url_edit.text().strip(),
            "proxy_url": self.proxy_edit.text().strip(),
        }

    def _emit_live(self) -> None:
        self.settings_changed.emit(self._collect())

    def _save_and_close(self) -> None:
        self.settings_changed.emit(self._collect())
        self.accept()


# END OF settings_dialog.py