"""设置对话框 — OCR 引擎 + AI API 配置"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QGroupBox, QRadioButton, QMessageBox,
    QTabWidget, QWidget, QLineEdit, QSpinBox,
    QComboBox, QCheckBox, QApplication,
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QFont
import logging

logger = logging.getLogger(__name__)

ENGINES = [
    ("paddleocr", "PaddleOCR", "百度开源，中文识别最准，需 paddlepaddle + paddleocr"),
    ("easyocr", "EasyOCR", "纯 Python，中英文混合，需 easyocr"),
]


def _provider_presets():
    try:
        from mistake_book.services.ai_analyzer import get_provider_presets
        return get_provider_presets()
    except Exception:
        return {}


class _APIKeyInput(QLineEdit):
    """带眼睛切换的 API Key 输入框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("sk-xxxxxxxx")
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFont(QFont("Consolas", 10))
        self.setClearButtonEnabled(True)


class SettingsDialog(QDialog):
    """统一设置对话框 — OCR 引擎 + AI API"""

    api_saved = pyqtSignal()

    def __init__(self, settings, ocr_engine, config_path, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._ocr_engine = ocr_engine
        self._config_path = config_path
        self._providers = _provider_presets()
        self._init_ui()
        self._load()

    # ── UI 组装 ──
    def _init_ui(self):
        self.setWindowTitle("设置")
        self.setMinimumSize(480, 520)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._ocr_tab(), "OCR 引擎")
        tabs.addTab(self._api_tab(), "AI API")
        layout.addWidget(tabs)

        # 底部按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        save_btn = QPushButton("保存")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._on_save)
        save_btn.setStyleSheet(
            "QPushButton { background: #3498db; color: #fff; font-weight: bold; "
            "padding: 8px 24px; border: none; border-radius: 4px; }"
            "QPushButton:hover { background: #2980b9; }"
        )
        btn_layout.addWidget(save_btn)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.reject)
        close_btn.setStyleSheet(
            "padding: 8px 20px; background: #95a5a6; color: #fff; "
            "border: none; border-radius: 4px;"
        )
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

        # OCR 状态定时刷新
        self._ocr_timer = QTimer(self)
        self._ocr_timer.timeout.connect(self._refresh_ocr_status)
        self._ocr_timer.start(2000)

    # ── OCR Tab ──
    def _ocr_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(12)

        # 引擎选择
        group = QGroupBox("引擎选择")
        gl = QVBoxLayout()
        self._engine_radios = {}
        for eng_id, eng_label, eng_desc in ENGINES:
            rb = QRadioButton(f"{eng_label} — {eng_desc}")
            rb.setProperty("engine_id", eng_id)
            self._engine_radios[eng_id] = rb
            gl.addWidget(rb)
        group.setLayout(gl)
        layout.addWidget(group)

        # 状态
        status_group = QGroupBox("引擎状态")
        sl = QVBoxLayout()
        self._ocr_status = QLabel()
        self._ocr_status.setStyleSheet("font-size: 11pt; padding: 4px;")
        self._ocr_status.setWordWrap(True)
        sl.addWidget(self._ocr_status)
        status_group.setLayout(sl)
        layout.addWidget(status_group)
        layout.addStretch()
        return w

    # ── API Tab ──
    def _api_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        # 提供商
        pgroup = QGroupBox("提供商")
        pl = QVBoxLayout()
        pl.setSpacing(6)
        radio_row = QHBoxLayout()
        self._provider_radios = {}
        for pid, preset in self._providers.items():
            rb = QRadioButton(preset.get("label", pid))
            rb.setProperty("provider_id", pid)
            rb.toggled.connect(self._on_provider_changed)
            self._provider_radios[pid] = rb
            radio_row.addWidget(rb)
        pl.addLayout(radio_row)
        self._provider_tier = QLabel("")
        self._provider_tier.setStyleSheet("font-size: 9pt; color: #7f8c8d; padding-left: 4px;")
        pl.addWidget(self._provider_tier)
        pgroup.setLayout(pl)
        layout.addWidget(pgroup)

        # API Key
        kgroup = QGroupBox("API Key")
        kl = QVBoxLayout()
        kr = QHBoxLayout()
        kr.setSpacing(6)
        self._api_key_input = _APIKeyInput(self)
        kr.addWidget(self._api_key_input)
        self._eye_btn = QPushButton("👁")
        self._eye_btn.setFixedWidth(36)
        self._eye_btn.setCheckable(True)
        self._eye_btn.setToolTip("显示/隐藏")
        self._eye_btn.toggled.connect(self._toggle_key_visibility)
        kr.addWidget(self._eye_btn)
        kl.addLayout(kr)
        self._key_status = QLabel("")
        self._key_status.setStyleSheet("font-size: 10pt; color: #95a5a6;")
        kl.addWidget(self._key_status)
        self._key_help = QLabel(
            '<a href="https://dashscope.console.aliyun.com/apiKey">获取通义千问 Key</a>  |  '
            '<a href="https://platform.deepseek.com/api_keys">获取 DeepSeek Key</a>'
        )
        self._key_help.setOpenExternalLinks(True)
        self._key_help.setStyleSheet("font-size: 9pt;")
        kl.addWidget(self._key_help)
        kgroup.setLayout(kl)
        layout.addWidget(kgroup)

        # 测试 & 清除
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self._test_btn = QPushButton("测试连接")
        self._test_btn.clicked.connect(self._test_connection)
        btn_row.addWidget(self._test_btn)
        clear_btn = QPushButton("清除 Key")
        clear_btn.clicked.connect(self._clear_key)
        clear_btn.setStyleSheet(
            "QPushButton { background: #e74c3c; color: #fff; padding: 6px 14px; "
            "border: none; border-radius: 4px; }"
            "QPushButton:hover { background: #c0392b; }"
        )
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)

        # 高级选项
        adv = QGroupBox("高级选项")
        adv.setCheckable(True)
        adv.setChecked(False)
        al = QVBoxLayout()

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("API 地址:"))
        self._api_base = QLineEdit()
        self._api_base.setPlaceholderText("https://api.deepseek.com")
        self._api_base.setFont(QFont("Consolas", 9))
        r1.addWidget(self._api_base)
        al.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("模型:"))
        self._model_combo = QComboBox()
        self._model_combo.setEditable(True)
        self._model_combo.setMinimumWidth(200)
        r2.addWidget(self._model_combo)
        al.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("超时(秒):"))
        self._timeout_spin = QSpinBox()
        self._timeout_spin.setRange(10, 180)
        self._timeout_spin.setValue(90)
        r3.addWidget(self._timeout_spin)
        r3.addStretch()
        al.addLayout(r3)

        self._vision_check = QCheckBox("视觉模式 — 图片直发 AI（需模型支持）")
        self._vision_check.setToolTip(
            "关闭：OCR 提取文字 → AI 分析\n"
            "开启：图片直接发给 AI\n"
            "仅通义千问 qwen-vl 系列支持视觉模式"
        )
        al.addWidget(self._vision_check)

        adv.setLayout(al)
        layout.addWidget(adv)

        # 测试结果
        self._result_label = QLabel("")
        self._result_label.setWordWrap(True)
        self._result_label.setStyleSheet("font-size: 10pt;")
        layout.addWidget(self._result_label)

        layout.addStretch()
        return w

    # ── 数据加载 ──
    def _load(self):
        # OCR
        current = self._settings.ocr_engine
        if current in self._engine_radios:
            self._engine_radios[current].setChecked(True)
        self._refresh_ocr_status()

        # API
        provider = self._settings.ai_provider or "deepseek"
        if provider in self._provider_radios:
            self._provider_radios[provider].setChecked(True)
        if self._settings.ai_api_key:
            self._api_key_input.setText(self._settings.ai_api_key)
        if self._settings.ai_api_base:
            self._api_base.setText(self._settings.ai_api_base)
        if self._settings.ai_model:
            self._model_combo.setCurrentText(self._settings.ai_model)
        if self._settings.ai_timeout:
            self._timeout_spin.setValue(self._settings.ai_timeout)
        if hasattr(self._settings, 'ai_vision_enabled'):
            self._vision_check.setChecked(self._settings.ai_vision_enabled)
        self._update_key_status()

    # ── OCR 状态 ──
    def _refresh_ocr_status(self):
        if self._ocr_engine is None:
            self._ocr_status.setText("🔴 当前无可用 OCR 引擎")
            self._ocr_status.setStyleSheet("font-size: 11pt; color: #e74c3c; padding: 4px;")
            return
        name = getattr(self._ocr_engine, 'engine_name', 'Unknown')
        if hasattr(self._ocr_engine, 'is_initializing') and self._ocr_engine.is_initializing():
            self._ocr_status.setText(f"🔄 {name} — 模型加载中...")
            self._ocr_status.setStyleSheet("font-size: 11pt; color: #f39c12; padding: 4px;")
        elif self._ocr_engine.is_available():
            self._ocr_status.setText(f"🟢 {name} — 已就绪")
            self._ocr_status.setStyleSheet("font-size: 11pt; color: #27ae60; padding: 4px;")
        else:
            self._ocr_status.setText(f"🔴 {name} — 未安装或不可用")
            self._ocr_status.setStyleSheet("font-size: 11pt; color: #e74c3c; padding: 4px;")

    # ── API 逻辑 ──
    def _get_selected_provider(self) -> str:
        for pid, rb in self._provider_radios.items():
            if rb.isChecked():
                return pid
        return "custom"

    def _on_provider_changed(self):
        for pid, rb in self._provider_radios.items():
            if rb.isChecked():
                preset = self._providers.get(pid, {})
                self._provider_tier.setText(preset.get("tier", ""))
                if pid != "custom":
                    self._api_base.setText(preset.get("api_base", ""))
                self._model_combo.clear()
                for m in preset.get("models", []):
                    self._model_combo.addItem(m)
                dm = preset.get("model", "")
                if dm:
                    idx = self._model_combo.findText(dm)
                    if idx >= 0:
                        self._model_combo.setCurrentIndex(idx)
                    else:
                        self._model_combo.setCurrentText(dm)
                vision_ok = preset.get("vision_supported", False)
                self._vision_check.setEnabled(vision_ok)
                if not vision_ok:
                    self._vision_check.setChecked(False)
                    self._vision_check.setText(f"视觉模式 — {preset.get('label', pid)} 暂不支持")
                else:
                    self._vision_check.setText(f"视觉模式 — 图片直发 AI（{preset.get('label', pid)} 支持）")
                self._update_key_status()
                break

    def _toggle_key_visibility(self, checked: bool):
        self._eye_btn.setText("🙈" if checked else "👁")
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self._api_key_input.setEchoMode(mode)

    def _update_key_status(self):
        key = self._api_key_input.text().strip()
        if key:
            provider = self._get_selected_provider()
            preset = self._providers.get(provider, {})
            self._key_status.setText(
                f"已设置 {preset.get('label', provider)} API Key ({len(key)} 字符)"
            )
            self._key_status.setStyleSheet("font-size: 10pt; color: #27ae60;")
        else:
            self._key_status.setText("未设置 API Key")
            self._key_status.setStyleSheet("font-size: 10pt; color: #e74c3c;")

    def _show_result(self, text: str, success: bool):
        self._result_label.setText(text)
        self._result_label.setStyleSheet(
            f"font-size: 10pt; color: {'#27ae60' if success else '#e74c3c'};"
        )

    def _test_connection(self):
        from mistake_book.services.ai_analyzer import AIAnalyzer
        key = self._api_key_input.text().strip()
        api_base = self._api_base.text().strip()
        model = self._model_combo.currentText().strip()
        provider = self._get_selected_provider()
        if not key:
            self._show_result("请先填写 API Key", False)
            return
        if not api_base:
            self._show_result("请填写 API 地址", False)
            return

        self._test_btn.setEnabled(False)
        self._test_btn.setText("测试中...")
        self._show_result("正在连接...", True)
        QApplication.processEvents()

        class _TestWorker(QThread):
            finished = pyqtSignal(bool, str)
            def run(self):
                a = AIAnalyzer()
                ok, msg = a.test_connection(provider, key, api_base, model)
                self.finished.emit(ok, msg)

        self._worker = _TestWorker(self)
        self._worker.finished.connect(self._on_test_finished)
        self._worker.start()

    def _on_test_finished(self, success: bool, message: str):
        self._test_btn.setEnabled(True)
        self._test_btn.setText("测试连接")
        self._show_result(message, success)

    def _clear_key(self):
        reply = QMessageBox.question(
            self, "确认清除", "确定要清除 API Key 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._api_key_input.clear()
            self._settings.ai_api_key = ""
            self._update_key_status()

    # ── 保存 ──
    def _on_save(self):
        # OCR
        for eng_id, rb in self._engine_radios.items():
            if rb.isChecked():
                old = self._settings.ocr_engine
                self._settings.ocr_engine = eng_id
                if old != eng_id:
                    QMessageBox.information(
                        self, "OCR 引擎",
                        f"已切换为 {eng_id}\n重启应用后生效"
                    )
                break

        # API
        provider = self._get_selected_provider()
        key = self._api_key_input.text().strip()
        api_base = self._api_base.text().strip()
        model = self._model_combo.currentText().strip()

        self._settings.ai_provider = provider
        self._settings.ai_api_key = key
        self._settings.ai_api_base = api_base
        self._settings.ai_model = model
        self._settings.ai_timeout = self._timeout_spin.value()
        self._settings.ai_vision_enabled = self._vision_check.isChecked()

        self._settings.save(self._config_path)
        self._update_key_status()
        self.api_saved.emit()
        self.accept()
