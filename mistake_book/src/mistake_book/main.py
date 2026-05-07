"""QApplication入口 + 全局异常捕获"""

import sys
import os

# ===== 配置模型存储路径（在导入任何库之前） =====
os.environ['EASYOCR_MODULE_PATH'] = 'D:/EasyOCR'
os.environ['TORCH_HOME'] = 'D:/PyTorch'
os.environ['PYTORCH_ENABLE_MPS_FALLBACK'] = '1'
os.environ['FLAGS_use_onednn'] = '0'  # PaddlePaddle 禁用 oneDNN，避免 OCR 识别时报错

import warnings
warnings.filterwarnings('ignore', category=UserWarning, message='.*pin_memory.*')

try:
    import torch
    _TORCH_AVAILABLE = True
except ImportError:
    _TORCH_AVAILABLE = False
except Exception:
    _TORCH_AVAILABLE = False

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
from mistake_book.config.paths import get_app_paths
from mistake_book.config.settings import Settings
from mistake_book.database.db_manager import DatabaseManager
from mistake_book.core.data_manager import DataManager
from mistake_book.core.review_scheduler import ReviewScheduler
from mistake_book.services import QuestionService, ReviewService, UIService
from mistake_book.ui.main_window.window import MainWindow
from mistake_book.ui.main_window.controller import MainWindowController
from mistake_book.ui.factories.dialog_factory import DialogFactory
from mistake_book.ui.events.event_bus import EventBus
from mistake_book.ui.events.events import QuestionAddedEvent
from mistake_book.utils.logger import setup_logger

logger = setup_logger()


def exception_hook(exc_type, exc_value, exc_traceback):
    logger.error("未捕获的异常", exc_info=(exc_type, exc_value, exc_traceback))


def main():
    sys.excepthook = exception_hook

    app = QApplication(sys.argv)
    app.setApplicationName("错题本")
    app.setOrganizationName("MistakeBook")

    paths = get_app_paths()
    settings = Settings.load(paths.config_file)
    db_manager = DatabaseManager(paths.database_file)
    data_manager = DataManager(db_manager)
    scheduler = ReviewScheduler()

    from mistake_book.services.ocr_engine import create_ocr_engine
    ocr_engine = create_ocr_engine(engine_type=settings.ocr_engine, async_init=True)
    question_service = QuestionService(data_manager, ocr_engine)
    review_service = ReviewService(data_manager, scheduler)
    ui_service = UIService(data_manager)

    from mistake_book.services.http_upload import MobileUploadServer
    mobile_server = MobileUploadServer(paths.images_dir, port=8888, ocr_engine=ocr_engine, settings=settings)
    mobile_server.start()

    services = {
        'question_service': question_service,
        'review_service': review_service,
        'ui_service': ui_service,
        'mobile_server': mobile_server,
        'settings': settings,
    }

    event_bus = EventBus()

    import queue as _queue
    from mistake_book.ui.dialogs.review_pending import ReviewPendingDialog

    def _check_pending_questions():
        try:
            while True:
                pending_data = mobile_server.pending_queue.get_nowait()
                logger.info(f"收到待审批错题: {pending_data.get('content', '')[:30]}...")
                dialog = ReviewPendingDialog(pending_data, question_service)
                dialog.exec()
                if dialog.result() == 1:
                    event_bus.publish(QuestionAddedEvent(question_id=-1, question_data={}))
        except _queue.Empty:
            pass

    _pending_timer = QTimer()
    _pending_timer.timeout.connect(_check_pending_questions)
    _pending_timer.start(2000)

    dialog_factory = DialogFactory(services, event_bus)
    controller = MainWindowController(services, dialog_factory, event_bus)
    window = MainWindow(controller)
    window.show()

    logger.info("应用程序启动成功")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
