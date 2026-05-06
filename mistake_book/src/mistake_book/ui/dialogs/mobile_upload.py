"""手机上传对话框 - 显示 QR 码和上传 URL"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QApplication,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
from io import BytesIO
import logging

logger = logging.getLogger(__name__)


class MobileUploadDialog(QDialog):
    """手机上传对话框"""

    def __init__(self, mobile_server, parent=None):
        super().__init__(parent)
        self._server = mobile_server
        self.setWindowTitle("手机上传")
        self.setMinimumSize(400, 480)
        self.setMaximumSize(500, 560)
        self._init_ui()
        self._start_status_timer()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # 标题
        title = QLabel("手机拍照上传")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 16pt; font-weight: bold; color: #2c3e50;")
        layout.addWidget(title)

        # 说明
        hint = QLabel("确保手机和电脑连接同一 WiFi\n用手机扫描二维码或输入网址")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("font-size: 10pt; color: #7f8c8d;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # QR 码
        self._qr_label = QLabel()
        self._qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._qr_label.setMinimumSize(250, 250)
        self._qr_label.setStyleSheet(
            "border: 2px solid #ecf0f1; border-radius: 8px; padding: 8px; background: #fff;"
        )
        self._load_qr()
        layout.addWidget(self._qr_label)

        # URL 显示 + 复制按钮
        url_layout = QHBoxLayout()
        url_layout.setSpacing(8)

        self._url_input = QLineEdit()
        self._url_input.setText(self._server.url)
        self._url_input.setReadOnly(True)
        self._url_input.setStyleSheet(
            "font-size: 11pt; padding: 6px; background: #f8f9fa; "
            "border: 1px solid #dee2e6; border-radius: 4px;"
        )
        url_layout.addWidget(self._url_input)

        copy_btn = QPushButton("复制")
        copy_btn.setFixedWidth(60)
        copy_btn.clicked.connect(self._copy_url)
        copy_btn.setStyleSheet(
            "padding: 6px 12px; background: #ecf0f1; border: 1px solid #bdc3c7; "
            "border-radius: 4px; font-size: 11pt;"
        )
        url_layout.addWidget(copy_btn)

        layout.addLayout(url_layout)

        # 状态
        self._status_label = QLabel()
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setStyleSheet("font-size: 11pt;")
        self._update_status()
        layout.addWidget(self._status_label)

        layout.addStretch()

        # 底部按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.setFixedWidth(100)
        close_btn.clicked.connect(self.accept)
        close_btn.setStyleSheet(
            "padding: 8px 20px; background: #95a5a6; color: #fff; "
            "border: none; border-radius: 6px; font-size: 12pt;"
        )
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

    def _load_qr(self):
        try:
            data = self._server.get_qr_image()
            if data:
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                scaled = pixmap.scaled(
                    240, 240,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._qr_label.setPixmap(scaled)
            else:
                self._qr_label.setText("QR 码生成失败")
        except Exception as e:
            logger.error(f"加载 QR 码失败: {e}")
            self._qr_label.setText("QR 码不可用")

    def _copy_url(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self._server.url)
        copy_btn = self.findChild(QPushButton)
        # 简单改变按钮文字
        for btn in self.findChildren(QPushButton):
            if btn.text() == "复制":
                btn.setText("已复制!")
                QTimer.singleShot(2000, lambda: btn.setText("复制"))
                break

    def _update_status(self):
        if self._server.is_running():
            self._status_label.setText(
                f"🟢 服务运行中  |  本机 IP: {self._server.get_ip()}"
            )
            self._status_label.setStyleSheet("font-size: 11pt; color: #27ae60;")
        else:
            self._status_label.setText("🔴 服务未启动，请检查端口是否被占用")
            self._status_label.setStyleSheet("font-size: 11pt; color: #e74c3c;")

    def _start_status_timer(self):
        timer = QTimer(self)
        timer.timeout.connect(self._update_status)
        timer.start(3000)
