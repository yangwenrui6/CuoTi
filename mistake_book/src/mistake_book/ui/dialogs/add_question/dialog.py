"""添加错题对话框 - UI组装器"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QGroupBox, QMessageBox, QScrollArea, QWidget, QApplication
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from mistake_book.ui.components import ImageUploader, OCRPanel, QuestionForm
from pathlib import Path
import logging

logger_dialog = logging.getLogger(__name__)


class AIAnalyzeWorker(QThread):
    """AI 分析后台线程"""
    finished = pyqtSignal(object)  # AIResult or None on error

    def __init__(self, ai_analyzer, image_path, ocr_text=""):
        super().__init__()
        self._ai = ai_analyzer
        self._path = image_path
        self._ocr_text = ocr_text

    def run(self):
        # 优先用 OCR 文本分析，兼容所有模型
        if self._ocr_text:
            result = self._ai.analyze_text(self._ocr_text)
        else:
            result = self._ai.analyze(Path(self._path))
        self.finished.emit(result)


class AddQuestionDialog(QDialog):
    """添加错题对话框 - 使用可复用组件"""

    def __init__(self, controller, parent=None, ai_analyzer=None):
        """
        初始化对话框

        Args:
            controller: AddQuestionController实例
            ai_analyzer: AI 分析器（可选）
        """
        super().__init__(parent)
        self.controller = controller
        self._ai_analyzer = ai_analyzer
        self._ai_worker = None
        self._current_image_path = ""
        self.setWindowTitle("➕ 添加错题")
        self.setMinimumSize(800, 700)

        # 创建组件
        self.image_uploader = ImageUploader()
        self.ocr_panel = OCRPanel(controller.question_service)
        self.question_form = QuestionForm()

        self._init_ui()
        self._connect_signals()

        # 更新OCR状态提示
        self._update_ocr_hint()
    
    def _init_ui(self):
        """初始化UI布局"""
        main_layout = QVBoxLayout(self)
        
        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
        # 滚动区域内容容器
        scroll_content = QWidget()
        content_layout = QVBoxLayout(scroll_content)
        
        # 图片上传区域
        upload_group = QGroupBox("📷 图片上传")
        upload_layout = QVBoxLayout()
        upload_layout.addWidget(self.image_uploader)

        # OCR + AI 按钮行
        recog_btn_layout = QHBoxLayout()
        self._ocr_btn = QPushButton("🔍 OCR 识别")
        self._ocr_btn.setStyleSheet(
            "QPushButton { padding: 8px 16px; background: #ecf0f1; border: none; "
            "border-radius: 6px; font-size: 12pt; }"
            "QPushButton:hover { background: #d5dbdb; }"
        )
        self._ocr_btn.clicked.connect(self._trigger_ocr)
        recog_btn_layout.addWidget(self._ocr_btn)

        self._ai_btn = QPushButton("🤖 AI 分析")
        self._ai_btn.setStyleSheet(
            "QPushButton { padding: 8px 16px; background: #8e44ad; color: #fff; "
            "border: none; border-radius: 6px; font-size: 12pt; }"
            "QPushButton:hover { background: #7d3c98; }"
            "QPushButton:disabled { background: #bdc3c7; }"
        )
        self._ai_btn.clicked.connect(self._trigger_ai)
        self._ai_btn.setEnabled(self._ai_analyzer is not None
                                and self._ai_analyzer.is_configured)
        recog_btn_layout.addWidget(self._ai_btn)
        upload_layout.addLayout(recog_btn_layout)

        upload_layout.addWidget(self.ocr_panel)
        upload_group.setLayout(upload_layout)
        content_layout.addWidget(upload_group)
        
        # 表单区域
        form_group = QGroupBox("📝 题目信息")
        form_layout = QVBoxLayout()
        form_layout.addWidget(self.question_form)
        form_group.setLayout(form_layout)
        content_layout.addWidget(form_group)
        
        # 设置滚动区域内容
        scroll_area.setWidget(scroll_content)
        main_layout.addWidget(scroll_area)
        
        # 按钮（固定在底部，不滚动）
        self._add_buttons(main_layout)
    
    def _add_buttons(self, layout):
        """添加底部按钮"""
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        # 取消按钮
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        # 保存按钮
        self.save_btn = QPushButton("💾 保存")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._on_save_clicked)
        btn_layout.addWidget(self.save_btn)
        
        layout.addLayout(btn_layout)
    
    def _connect_signals(self):
        """连接信号槽"""
        # 图片选择 -> 控制器处理 -> OCR识别
        self.image_uploader.image_selected.connect(
            self._on_image_selected
        )
        
        # OCR完成 -> 填充表单
        self.ocr_panel.recognition_completed.connect(
            self._on_ocr_completed
        )
        
        # OCR失败 -> 显示提示
        self.ocr_panel.recognition_failed.connect(
            self._on_ocr_failed
        )
    
    def _on_image_selected(self, image_path: str):
        """图片选择事件"""
        self._current_image_path = image_path
        self._ai_btn.setEnabled(self._ai_analyzer is not None
                                and self._ai_analyzer.is_configured)
        self.controller.on_image_selected(image_path)
        self.ocr_panel.recognize_image(image_path)

    def _trigger_ocr(self):
        """手动触发 OCR"""
        if self._current_image_path:
            self.ocr_panel.recognize_image(self._current_image_path)

    def _trigger_ai(self):
        """手动触发 AI 分析"""
        if not self._current_image_path or not self._ai_analyzer:
            return
        self._ai_btn.setEnabled(False)
        self._ai_btn.setText("⏳ AI 分析中...")
        self.ocr_panel.set_status("🤖 AI 正在分析题目，请稍候...")

        # 获取已有的 OCR 文字（如果有的话）
        current_text = self.question_form.get_data().get("content", "")

        self._ai_worker = AIAnalyzeWorker(
            self._ai_analyzer, self._current_image_path, current_text
        )
        self._ai_worker.finished.connect(self._on_ai_finished)
        self._ai_worker.start()

    def _on_ai_finished(self, result):
        """AI 分析完成"""
        self._ai_btn.setText("🤖 AI 分析")
        self._ai_btn.setEnabled(True)

        if result and result.success:
            self.ocr_panel.set_status(
                f"✅ AI 分析完成 ({result.elapsed_seconds:.1f}s) "
                f"科目={result.subject}, 题型={result.question_type}"
            )
            self.question_form.set_data({
                "subject": result.subject,
                "question_type": result.question_type,
                "content": result.content,
                "answer": result.answer,
                "explanation": result.explanation,
                "difficulty": result.difficulty,
            })
            self.question_form.focus_content()
        else:
            error = result.error if result else "未知错误"
            self.ocr_panel.set_status(f"❌ AI 分析失败: {error}")
            QMessageBox.warning(
                self, "AI 分析失败",
                f"{error}\n\n请重试或改用 OCR 识别。"
            )
    
    def _on_ocr_completed(self, text: str):
        """OCR识别完成"""
        # 通过控制器处理文本
        processed_text = self.controller.on_ocr_completed(text)
        
        # 填充到表单
        self.question_form.set_content(processed_text)
        
        # 聚焦到题目内容，方便用户编辑
        self.question_form.focus_content()
    
    def _on_ocr_failed(self, message: str):
        """OCR识别失败"""
        # 如果是严重错误，显示对话框
        if "下载模型" in message or "网络" in message:
            QMessageBox.warning(
                self, 
                "OCR初始化提示", 
                f"{message}\n\n"
                "提示：\n"
                "• 首次使用需要下载模型文件（约100-200MB）\n"
                "• 请确保网络连接稳定\n"
                "• 下载完成后会自动保存，下次使用不需要重新下载\n\n"
                "如果下载失败，请检查网络连接后重试。"
            )
    
    def _on_save_clicked(self):
        """保存按钮点击"""
        # 禁用保存按钮，防止重复点击
        self.save_btn.setEnabled(False)
        self.save_btn.setText("保存中...")
        
        try:
            # 验证表单
            valid, error_msg = self.question_form.validate()
            if not valid:
                QMessageBox.warning(self, "验证失败", error_msg)
                return
            
            # 获取表单数据
            data = self.question_form.get_data()
            data['image_path'] = self.image_uploader.get_image_path()
            
            # 调用控制器保存
            success, message = self.controller.save_question(data)
            
            if success:
                # 保存成功，关闭对话框
                self.accept()
            else:
                # 保存失败，显示错误
                QMessageBox.warning(self, "保存失败", message)
                
        finally:
            # 恢复按钮状态
            self.save_btn.setEnabled(True)
            self.save_btn.setText("💾 保存")
    
    def _update_ocr_hint(self):
        """更新OCR状态提示"""
        if not self.controller.question_service.ocr_engine:
            self.image_uploader.set_hint_text(
                "📸 拖拽图片到此处\n或点击上传图片\n"
                "⚠️ OCR功能未启用"
            )
            return

        ocr_engine = self.controller.question_service.ocr_engine
        if hasattr(ocr_engine, 'is_initializing') and ocr_engine.is_initializing():
            self.image_uploader.set_hint_text(
                "📸 拖拽图片到此处\n或点击上传图片\n"
                "⏳ OCR模型正在后台下载中...\n"
                "（首次使用需要几分钟）"
            )
        elif hasattr(ocr_engine, '_initialized') and ocr_engine._initialized:
            self.image_uploader.set_hint_text(
                "📸 拖拽图片到此处\n或点击上传图片\n"
                "✅ 自动识别文字到题目内容"
            )
        else:
            self.image_uploader.set_hint_text(
                "📸 拖拽图片到此处\n或点击上传图片\n"
                "自动识别文字到题目内容"
            )

    def preload_image(self, image_path: str):
        """预加载图片（用于手机上传等外部触发场景）"""
        if self.image_uploader.set_image(image_path):
            self._on_image_selected(image_path)
