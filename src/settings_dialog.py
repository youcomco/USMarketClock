from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from .config import AVAILABLE_SESSIONS, DEFAULT_VISIBLE_SESSIONS, THEMES


class SettingsDialog(QDialog):
    settings_changed = pyqtSignal(dict)

    def __init__(self, settings: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("تنظیمات ویجت بازار آمریکا")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumWidth(410)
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

        self.chk_news = QCheckBox("نمایش مارکر اخبار اقتصادی روی نوار نیویورک")
        self.chk_news.setChecked(bool(self._settings["show_news_markers"]))

        self.chk_start = QCheckBox("اجرای خودکار هنگام بالا آمدن ویندوز")
        self.chk_start.setChecked(bool(self._settings["auto_start"]))

        form.addRow("تم ظاهری:", self.theme_combo)
        form.addRow("ساعت پیش‌فرض:", self.tz_combo)
        form.addRow("شفافیت شیشه‌ای:", op_row)
        form.addRow("", self.chk_top)
        form.addRow("", self.chk_ext)
        form.addRow("", self.chk_news)
        form.addRow("", self.chk_start)
        layout.addLayout(form)

        # انتخاب تکی سشن‌های قابل نمایش
        valid_keys = {k for k, _ in AVAILABLE_SESSIONS}
        raw_sessions = self._settings.get("visible_sessions", DEFAULT_VISIBLE_SESSIONS)
        if isinstance(raw_sessions, list):
            selected_sessions = {k for k in raw_sessions if isinstance(k, str)} & valid_keys
        else:
            selected_sessions = set(DEFAULT_VISIBLE_SESSIONS)
        if not selected_sessions:
            selected_sessions = {"ny"}

        sessions_group = QGroupBox("سشن‌های قابل نمایش روی ویجت")
        sessions_layout = QVBoxLayout(sessions_group)
        grid = QGridLayout()
        self._session_checks: dict[str, QCheckBox] = {}
        for i, (key, title) in enumerate(AVAILABLE_SESSIONS):
            chk = QCheckBox(title)
            chk.setChecked(key in selected_sessions)
            chk.toggled.connect(
                lambda checked, k=key: self._on_session_toggled(k, checked)
            )
            self._session_checks[key] = chk
            grid.addWidget(chk, i // 2, i % 2)
        sessions_layout.addLayout(grid)

        self._session_hint = QLabel("")
        self._session_hint.setStyleSheet("color: gray; font-size: 8pt;")
        self._session_hint.setWordWrap(True)
        sessions_layout.addWidget(self._session_hint)
        layout.addWidget(sessions_group)

        net_form = QFormLayout()
        self.url_edit = QLineEdit(str(self._settings.get("events_url", "")))
        self.url_edit.setPlaceholderText(
            "https://raw.githubusercontent.com/youcomco/USMarketClock/main/data/events.json"
        )
        self.url_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        self.proxy_edit = QLineEdit(str(self._settings.get("proxy_url", "")))
        self.proxy_edit.setPlaceholderText("اختیاری: http://127.0.0.1:10809")
        self.proxy_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        net_form.addRow("لینک JSON گیتهاب:", self.url_edit)
        net_form.addRow("پروکسی (اختیاری):", self.proxy_edit)
        layout.addLayout(net_form)

        self._sync_ny_dependent_controls()

        # پیش‌نمایش زنده هنگام تغییر تم، شفافیت یا گزینه‌های نمایشی
        for sig in (
            self.theme_combo.currentIndexChanged,
            self.tz_combo.currentIndexChanged,
            self.opacity_slider.valueChanged,
            self.chk_ext.toggled,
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

    def _sync_ny_dependent_controls(self) -> None:
        ny_enabled = (
            self._session_checks["ny"].isChecked()
            if "ny" in self._session_checks
            else False
        )
        self.chk_ext.setEnabled(ny_enabled)
        self.chk_news.setEnabled(ny_enabled)
        if ny_enabled:
            self._session_hint.setText("حداقل یک سشن باید فعال بمونه.")
        else:
            self._session_hint.setText(
                "با خاموش شدن New York، پیش‌بازار/پس‌بازار و مارکر اخبار روی نوار دیده نمی‌شن (متن خبر بعدی می‌مونه)."
            )

    def _on_session_toggled(self, key: str, checked: bool) -> None:
        if not checked and not any(cb.isChecked() for cb in self._session_checks.values()):
            cb = self._session_checks[key]
            cb.blockSignals(True)
            cb.setChecked(True)
            cb.blockSignals(False)
            self._session_hint.setText("حداقل یک سشن باید فعال بمونه.")
            return
        self._sync_ny_dependent_controls()
        self._emit_live()

    def _collect(self) -> dict[str, Any]:
        selected = [
            key
            for key, _ in AVAILABLE_SESSIONS
            if self._session_checks[key].isChecked()
        ]
        return {
            **self._settings,
            "theme": self.theme_combo.currentData(),
            "timezone": self.tz_combo.currentData(),
            "opacity": self.opacity_slider.value(),
            "always_on_top": self.chk_top.isChecked(),
            "show_extended": self.chk_ext.isChecked(),
            "visible_sessions": selected or ["ny"],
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