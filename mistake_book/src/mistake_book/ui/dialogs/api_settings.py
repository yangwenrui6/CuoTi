"""API 设置对话框 - 管理 AI API Key 和提供商配置"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QGroupBox, QRadioButton,
    QSpinBox, QFrame, QMessageBox, QApplication,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
import logging

from mistake_book.services.ai_analyzer import get_provider_presets

logger = logging.getLogger(__name__)


class APIKeyInput(QLineEdit):
    """带眼睛切换的 API Key 输入框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("sk-xxxxxxxx")
        self.setEchoMode(QLineEdit.EchoMode.Password)
        font = QFont("Consolas", 10)
        self.setFont(font)
        self.setClearButtonEnabled(True)

    def set_key(self, key: str):
        """设置 Key 并保持密码模式"""
        if key:
            self.setText(key)
        else:
            self.clear()

    def get_key(self) -> str:
        return self.text().strip()


class APIKeyRow(QHBoxLayout):
    """API Key 行：输入框 + 眼睛按钮 + 状态"""

    def __init__(self, parent=None):
        super().__init__()
        self.setSpacing(4)

        self.input = APIKeyInput(parent)
        self.addWidget(self.input)

        self.eye_btn = QPushButton("👁")
        self.eye_btn.setFixedWidth(36)
        self.eye_btn.setCheckable(True)
        self.eye_btn.setToolTip("显示/隐藏 API Key")
        self.eye_btn.toggled.connect(self._toggle_visibility)
        self.addWidget(self.eye_btn)

    def _toggle_visibility(self, checked: bool):
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.eye_btn.setText("🙈" if checked else "👁")
        self.input.setEchoMode(mode)

    def reset_visibility(self):
        """重置为隐藏状态"""
        self.eye_btn.setChecked(False)
        self.input.setEchoMode(QLineEdit.EchoMode.Password)
        self.eye_btn.setText("👁")


class APISettingsDialog(QDialog):
    """API 设置对话框"""

    api_saved = pyqtSignal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._providers = get_provider_presets()
        self._init_ui()
        self._load_settings()

    def _init_ui(self):
        self.setWindowTitle("API 设置")
        self.setMinimumWidth(480)
        self.setMaximumHeight(550)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # 提供商选择
        provider_group = QGroupBox("提供商")
        provider_layout = QHBoxLayout()
        self._provider_radios = {}
        for i, (pid, preset) in enumerate(self._providers.items()):
            rb = QRadioButton(preset["label"])
            rb.setProperty("provider_id", pid)
            rb.toggled.connect(self._on_provider_changed)
            self._provider_radios[pid] = rb
            provider_layout.addWidget(rb)
        provider_group.setLayout(provider_layout)
        layout.addWidget(provider_group)

        # API Key
        key_group = QGroupBox("API Key")
        key_layout = QVBoxLayout()
        self._key_row = APIKeyRow()
        key_layout.addLayout(self._key_row)

        # 状态提示
        self._key_status = QLabel("")
        self._key_status.setStyleSheet("font-size: 10pt; color: #95a5a6;")
        key_layout.addWidget(self._key_status)
        key_group.setLayout(key_layout)
        layout.addWidget(key_group)

        # 按钮行
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self._test_btn = QPushButton("测试连接")
        self._test_btn.clicked.connect(self._on_test)
        btn_layout.addWidget(self._test_btn)

        self._save_btn = QPushButton("保存")
        self._save_btn.setDefault(True)
        self._save_btn.setStyleSheet(
            "QPushButton { background: #3498db; color: #fff; font-weight: bold; "
            "padding: 8px 24px; border: none; border-radius: 4px; }"
            "QPushButton:hover { background: #2980b9; }"
        )
        self._save_btn.clicked.connect(self._on_save)
        btn_layout.addWidget(self._save_btn)

        self._clear_btn = QPushButton("清除")
        self._clear_btn.setStyleSheet(
            "QPushButton { background: #e74c3c; color: #fff; padding: 8px 16px; "
            "border: none; border-radius: 4px; }"
            "QPushButton:hover { background: #c0392b; }"
        )
        self._clear_btn.clicked.connect(self._on_clear)
        btn_layout.addWidget(self._clear_btn)

        layout.addLayout(btn_layout)

        # 高级选项（可折叠）
        self._advanced_group = QGroupBox("高级选项")
        self._advanced_group.setCheckable(True)
        self._advanced_group.setChecked(False)
        adv_layout = QVBoxLayout()

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("API 地址:"))
        self._api_base_input = QLineEdit()
        self._api_base_input.setPlaceholderText("https://api.deepseek.com")
        self._api_base_input.setFont(QFont("Consolas", 9))
        row1.addWidget(self._api_base_input)
        adv_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("模型:"))
        from PyQt6.QtWidgets import QComboBox
        self._model_combo = QComboBox()
        self._model_combo.setEditable(True)
        self._model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._model_combo.setMinimumWidth(200)
        row2.addWidget(self._model_combo)
        adv_layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("超时(秒):"))
        self._timeout_spin = QSpinBox()
        self._timeout_spin.setRange(10, 180)
        self._timeout_spin.setValue(90)
        row3.addWidget(self._timeout_spin)
        row3.addStretch()
        adv_layout.addLayout(row3)

        # 视觉模式开关
        from PyQt6.QtWidgets import QCheckBox
        self._vision_check = QCheckBox("视觉模式 — 图片直发 AI（通义千问 qwen3.6-plus 支持）")
        self._vision_check.setToolTip(
            "关闭：OCR 提取文字 → AI 分析（兼容所有模型，推荐）\n"
            "开启：图片直接发给 AI（当前仅通义千问 qwen-vl 系列支持）\n"
            "DeepSeek 暂不支持多模态，选 DeepSeek 时此开关无效"
        )
        adv_layout.addWidget(self._vision_check)

        self._advanced_group.setLayout(adv_layout)
        layout.addWidget(self._advanced_group)

        # 结果状态
        self._result_label = QLabel("")
        self._result_label.setWordWrap(True)
        self._result_label.setStyleSheet("font-size: 10pt;")
        layout.addWidget(self._result_label)

    def _on_provider_changed(self):
        """提供商切换，自动填充 API 地址和模型列表"""
        for pid, rb in self._provider_radios.items():
            if rb.isChecked():
                preset = self._providers[pid]
                if pid != "custom":
                    self._api_base_input.setText(preset["api_base"])
                else:
                    self._api_base_input.clear()

                # 填充模型下拉列表
                self._model_combo.clear()
                models = preset.get("models", [])
                for m in models:
                    self._model_combo.addItem(m)
                default_model = preset.get("model", "")
                if default_model:
                    idx = self._model_combo.findText(default_model)
                    if idx >= 0:
                        self._model_combo.setCurrentIndex(idx)
                    else:
                        self._model_combo.setCurrentText(default_model)
                self._model_combo.setToolTip(
                    "下拉选择预设模型，或直接输入自定义模型名"
                )

                vision_ok = preset.get("vision_supported", False)
                self._vision_check.setEnabled(vision_ok)
                if not vision_ok:
                    self._vision_check.setChecked(False)
                    self._vision_check.setText(
                        f"视觉模式 — {preset['label']} 暂不支持多模态"
                    )
                else:
                    self._vision_check.setText(
                        f"视觉模式 — 图片直发 AI（{preset['label']} 支持）"
                    )
                break

    def _load_settings(self):
        """加载已保存的设置"""
        provider = self._settings.ai_provider or "deepseek"
        if provider in self._provider_radios:
            self._provider_radios[provider].setChecked(True)

        if self._settings.ai_api_key:
            self._key_row.input.set_key(self._settings.ai_api_key)
        if self._settings.ai_api_base:
            self._api_base_input.setText(self._settings.ai_api_base)
        if self._settings.ai_model:
            self._model_combo.setCurrentText(self._settings.ai_model)
        if self._settings.ai_timeout:
            self._timeout_spin.setValue(self._settings.ai_timeout)
        if hasattr(self._settings, 'ai_vision_enabled'):
            self._vision_check.setChecked(self._settings.ai_vision_enabled)

        self._update_key_status()

    def _get_selected_provider(self) -> str:
        for pid, rb in self._provider_radios.items():
            if rb.isChecked():
                return pid
        return "custom"

    def _update_key_status(self):
        key = self._key_row.input.get_key()
        if key:
            provider = self._get_selected_provider()
            preset = self._providers.get(provider, {})
            self._key_status.setText(
                f"已设置 {preset.get('label', provider)} API Key ({len(key)} 字符)"
            )
            self._key_status.setStyleSheet("font-size: 10pt; color: #27ae60;")
        else:
            self._key_status.setText(
                "未设置 API Key — 前往提供商网站注册获取"
            )
            self._key_status.setStyleSheet("font-size: 10pt; color: #e74c3c;")

    def _get_help_url(self) -> str:
        provider = self._get_selected_provider()
        urls = {
            "deepseek": "https://platform.deepseek.com/api_keys",
            "qwen": "https://dashscope.console.aliyun.com/apiKey",
        }
        return urls.get(provider, "")

    def _show_result(self, text: str, success: bool):
        self._result_label.setText(text)
        self._result_label.setStyleSheet(
            f"font-size: 10pt; color: {'#27ae60' if success else '#e74c3c'};"
        )

    def _on_test(self):
        """测试连接"""
        from mistake_book.services.ai_analyzer import AIAnalyzer
        key = self._key_row.input.get_key()
        api_base = self._api_base_input.text().strip()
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

        # 在后台线程中执行耗时操作这里用简单的异步方式
        from PyQt6.QtCore import QThread, pyqtSignal

        class TestWorker(QThread):
            finished = pyqtSignal(bool, str)

            def run(self):
                analyzer = AIAnalyzer()
                ok, msg = analyzer.test_connection(provider, key, api_base, model)
                self.finished.emit(ok, msg)

        self._worker = TestWorker(self)
        self._worker.finished.connect(self._on_test_finished)
        self._worker.start()

    def _on_test_finished(self, success: bool, message: str):
        self._test_btn.setEnabled(True)
        self._test_btn.setText("测试连接")
        self._show_result(message, success)

    def _on_save(self):
        """保存设置"""
        provider = self._get_selected_provider()
        key = self._key_row.input.get_key()
        api_base = self._api_base_input.text().strip()
        model = self._model_combo.currentText().strip()

        if key and not api_base:
            QMessageBox.warning(self, "提示", "请填写 API 地址")
            return

        self._settings.ai_provider = provider
        self._settings.ai_api_key = key
        self._settings.ai_api_base = api_base
        self._settings.ai_model = model
        self._settings.ai_timeout = self._timeout_spin.value()
        self._settings.ai_vision_enabled = self._vision_check.isChecked()

        self._update_key_status()
        self._key_row.reset_visibility()
        self.api_saved.emit()
        QMessageBox.information(self, "保存成功", "API 设置已保存")
        self.accept()

    def _on_clear(self):
        """清除 Key"""
        reply = QMessageBox.question(
            self, "确认清除",
            "确定要清除已保存的 API Key 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._key_row.input.clear()
            self._settings.ai_api_key = ""
            self._update_key_status()
            self._key_row.reset_visibility()
