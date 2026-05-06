"""待审批错题对话框 - 审核手机端提交的错题"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QGroupBox, QFormLayout, QMessageBox, QScrollArea, QWidget,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

QUESTION_TYPE_MAP = {
    "选择题": "SINGLE_CHOICE",
    "填空题": "FILL_BLANK",
    "简答题": "SHORT_ANSWER",
    "计算题": "CALCULATION",
    "判断题": "TRUE_FALSE",
    "其他": "OTHER",
}


class ReviewPendingDialog(QDialog):
    """待审批错题审核对话框"""

    approved = pyqtSignal(dict)   # 审批通过，传出错题数据
    rejected = pyqtSignal(dict)   # 审批拒绝

    def __init__(self, pending_data: dict, question_service, parent=None):
        super().__init__(parent)
        self._data = pending_data
        self._question_service = question_service
        self.setWindowTitle("审批新错题")
        self.setMinimumSize(550, 620)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # 标题
        title = QLabel("您有一个新错题从手机上传过来了")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 14pt; font-weight: bold; color: #2c3e50; padding: 8px;")
        title.setWordWrap(True)
        layout.addWidget(title)

        # 滚动区域
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)

        # 图片预览
        img_group = QGroupBox("题目图片")
        img_layout = QVBoxLayout()
        self._img_label = QLabel()
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setMinimumHeight(160)
        self._img_label.setStyleSheet(
            "border: 1px solid #dee2e6; border-radius: 6px; background: #f8f9fa;"
        )
        self._load_image()
        img_layout.addWidget(self._img_label)
        img_group.setLayout(img_layout)
        scroll_layout.addWidget(img_group)

        # 题目信息
        info_group = QGroupBox("错题信息")
        form = QFormLayout()

        subject = QLabel(self._data.get("subject", ""))
        subject.setStyleSheet("font-size: 12pt;")
        form.addRow("科目:", subject)

        qtype = QLabel(self._data.get("question_type", ""))
        qtype.setStyleSheet("font-size: 12pt;")
        form.addRow("题型:", qtype)

        content = QLabel(self._data.get("content", ""))
        content.setWordWrap(True)
        content.setStyleSheet("font-size: 12pt; background: #f8f9fa; padding: 8px; border-radius: 4px;")
        form.addRow("题目内容:", content)

        answer = QLabel(self._data.get("answer", ""))
        answer.setWordWrap(True)
        answer.setStyleSheet("font-size: 12pt; background: #f8f9fa; padding: 8px; border-radius: 4px;")
        form.addRow("正确答案:", answer)

        explanation = self._data.get("explanation", "")
        if explanation:
            expl = QLabel(explanation)
            expl.setWordWrap(True)
            expl.setStyleSheet("font-size: 11pt; color: #7f8c8d;")
            form.addRow("解析:", expl)

        difficulty = QLabel("⭐" * self._data.get("difficulty", 3))
        form.addRow("难度:", difficulty)

        info_group.setLayout(form)
        scroll_layout.addWidget(info_group)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        reject_btn = QPushButton("拒绝")
        reject_btn.setFixedWidth(100)
        reject_btn.clicked.connect(self._on_reject)
        reject_btn.setStyleSheet(
            "padding: 10px 20px; background: #e74c3c; color: #fff; "
            "border: none; border-radius: 6px; font-size: 13pt;"
        )
        btn_layout.addWidget(reject_btn)

        approve_btn = QPushButton("✓ 审批通过")
        approve_btn.setFixedWidth(140)
        approve_btn.clicked.connect(self._on_approve)
        approve_btn.setDefault(True)
        approve_btn.setStyleSheet(
            "padding: 10px 20px; background: #27ae60; color: #fff; "
            "border: none; border-radius: 6px; font-size: 13pt;"
        )
        btn_layout.addWidget(approve_btn)

        layout.addLayout(btn_layout)

    def _load_image(self):
        image_path = self._data.get("image_path", "")
        if image_path and Path(image_path).exists():
            try:
                pixmap = QPixmap(image_path)
                scaled = pixmap.scaled(
                    400, 200,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._img_label.setPixmap(scaled)
                return
            except Exception as e:
                logger.warning(f"加载图片失败: {e}")
        self._img_label.setText("(无图片)")

    def _on_approve(self):
        """审批通过 - 保存到数据库"""
        try:
            question_data = {
                "subject": self._data.get("subject", ""),
                "question_type": QUESTION_TYPE_MAP.get(
                    self._data.get("question_type", "其他"), "OTHER"
                ),
                "content": self._data.get("content", ""),
                "answer": self._data.get("answer", ""),
                "explanation": self._data.get("explanation", ""),
                "difficulty": self._data.get("difficulty", 3),
                "image_path": self._data.get("image_path", ""),
            }
            success, message, qid = self._question_service.create_question(question_data)
            if success:
                QMessageBox.information(self, "审批通过", f"错题已入库，ID: {qid}")
                self.approved.emit(self._data)
                self.accept()
            else:
                QMessageBox.warning(self, "保存失败", message)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"审批失败: {e}")

    def _on_reject(self):
        """拒绝"""
        reply = QMessageBox.question(
            self, "确认拒绝", "确定要拒绝这个错题吗？\n图片文件会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.rejected.emit(self._data)
            self.reject()
