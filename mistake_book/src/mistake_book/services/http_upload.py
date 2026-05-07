"""HTTP 上传服务 - 手机端通过浏览器上传图片到错题本"""

import socket
import threading
import re
import json
import logging
import queue
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
from typing import Optional

from mistake_book.services.ai_analyzer import call_llm_api

logger = logging.getLogger(__name__)

_HTML_PATH = Path(__file__).parent.parent.parent.parent / "scripts" / "demo_v2.html"
MOBILE_PAGE_HTML = _HTML_PATH.read_text(encoding="utf-8")


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def parse_multipart(body: bytes, content_type: str) -> list:
    match = re.search(r'boundary=([^\s;]+)', content_type)
    if not match:
        return []
    boundary = match.group(1).encode()
    boundary_delim = b'--' + boundary
    parts = body.split(boundary_delim)
    results = []
    for part in parts:
        if not part or part == b'--' or part == b'--\r\n':
            continue
        part = part.lstrip(b'\r\n')
        if part.endswith(b'\r\n'):
            part = part[:-2]
        header_end = part.find(b'\r\n\r\n')
        if header_end == -1:
            continue
        header_section = part[:header_end].decode('utf-8', errors='replace')
        data = part[header_end + 4:]
        name_match = re.search(r'name="([^"]+)"', header_section)
        filename_match = re.search(r'filename="([^"]+)"', header_section)
        if name_match:
            name = name_match.group(1)
            filename = filename_match.group(1) if filename_match else ""
            results.append((name, filename, data))
    return results


def _json_response(handler, data: dict, status: int = 200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


BATCH_SYSTEM_PROMPT = (
    "你是错题分析助手。下面有多道题目，请逐一分析每道题，返回 JSON 数组。\n\n"
    "每道题提取：\n"
    "- subject: 科目（数学/语文/英语/物理/化学/生物/历史/地理/政治/其他）\n"
    "- type: 题型（选择题/填空题/简答题/计算题/判断题/其他）\n"
    "- content: 题目原文（尽量保留 OCR 原文，只修正明显错别字）\n"
    "- answer: 正确答案\n"
    "- explanation: 解题步骤（分步）\n"
    "- analysis: 知识点和易错点分析（格式: 知识点:xxx\\n易错点:xxx）\n"
    "- difficulty: 难度 1~5\n\n"
    "只返回 JSON 数组，不要其他文字。每个元素包含 index 字段与题号对应。"
)

CHAT_SYSTEM_PROMPT = "你是错题本 AI 学习助手。帮助学生分析错题、总结考点、搜索资料。回答简洁有条理。"


class UploadHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        logger.debug(f"HTTP: {format % args}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" or path == "/upload":
            self._serve_page()
        elif path == "/qr":
            self._serve_qr()
        elif path == "/ai-status":
            self._serve_ai_status()
        else:
            self.send_error(404)

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            if path == "/upload":
                self._handle_upload()
            elif path == "/recognize":
                self._handle_recognize()
            elif path == "/submit":
                self._handle_submit()
            elif path == "/batch-analyze":
                self._handle_batch_analyze()
            elif path == "/chat":
                self._handle_chat()
            else:
                self.send_error(404)
        except Exception as e:
            logger.error(f"POST {path} 处理失败: {e}", exc_info=True)
            try:
                _json_response(self, {"success": False, "message": str(e)}, 500)
            except Exception:
                pass

    def _serve_page(self):
        html = MOBILE_PAGE_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(html)

    def _serve_qr(self):
        qr_data = self.server.parent._get_qr_png()
        if qr_data:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(qr_data)))
            self.end_headers()
            self.wfile.write(qr_data)
        else:
            self.send_error(500, "QR code not available")

    def _serve_ai_status(self):
        settings = getattr(self.server.parent, "_settings", None)
        configured = bool(settings and settings.ai_api_key and settings.ai_api_base)
        _json_response(self, {
            "configured": configured,
            "model": settings.ai_model if configured else "",
        })

    def _handle_upload(self):
        content_type = self.headers.get("Content-Type", "")
        content_length = int(self.headers.get("Content-Length", 0))
        if not content_length:
            _json_response(self, {"success": False, "message": "Empty request"}, 400)
            return
        body = self.rfile.read(content_length)
        files = parse_multipart(body, content_type)
        for name, filename, data in files:
            if not filename or not data:
                continue
            path = self.server.parent._save_uploaded_file(filename, data)
            if path:
                _json_response(self, {"success": True, "image_path": str(path)})
                return
        _json_response(self, {"success": False, "message": "No files received"}, 400)

    def _handle_recognize(self):
        content_type = self.headers.get("Content-Type", "")
        content_length = int(self.headers.get("Content-Length", 0))
        if not content_length:
            _json_response(self, {"success": False, "message": "Empty request"}, 400)
            return
        body = self.rfile.read(content_length)
        files = parse_multipart(body, content_type)
        for name, filename, data in files:
            if not filename or not data:
                continue
            path = self.server.parent._save_uploaded_file(filename, data)
            if not path:
                continue
            logger.info(f"OCR 请求: {path}")
            ocr_engine = self.server.parent._ocr_engine
            if not ocr_engine or not ocr_engine.is_available():
                _json_response(self, {"success": False, "message": "OCR 未就绪", "image_path": str(path)})
                return
            if hasattr(ocr_engine, 'wait_for_init'):
                ocr_engine.wait_for_init(timeout=60)
            try:
                text = ocr_engine.recognize(path)
                _json_response(self, {"success": True, "text": text, "image_path": str(path)})
            except Exception as e:
                _json_response(self, {"success": False, "message": str(e), "image_path": str(path)})
            return
        _json_response(self, {"success": False, "message": "No image"}, 400)

    def _handle_submit(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if not content_length:
            _json_response(self, {"success": False, "message": "Empty request"}, 400)
            return
        body = self.rfile.read(content_length)
        try:
            body_str = body.decode("utf-8")
            data = json.loads(body_str)
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            _json_response(self, {"success": False, "message": f"数据解析失败: {e}"}, 400)
            return

        # 支持批量: {"questions": [{...}, ...]}
        questions = data.get("questions") if "questions" in data else [data]
        if not isinstance(questions, list):
            _json_response(self, {"success": False, "message": "questions 必须是数组"}, 400)
            return

        submitted = 0
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for q in questions:
            required = ["image_path", "subject", "question_type"]
            missing = [k for k in required if not q.get(k)]
            if missing:
                continue
            q["submitted_at"] = ts
            self.server.parent._pending_queue.put(q)
            submitted += 1
            logger.info(f"收到待审批错题: {q.get('subject')} - {q.get('content', '')[:30]}")

        _json_response(self, {"success": True, "submitted_count": submitted, "message": f"已提交 {submitted} 道题"})

    def _handle_batch_analyze(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if not content_length:
            _json_response(self, {"success": False, "message": "Empty request"}, 400)
            return
        body = self.rfile.read(content_length)
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            _json_response(self, {"success": False, "message": f"数据解析失败: {e}"}, 400)
            return

        questions = data.get("questions", [])
        if not questions:
            _json_response(self, {"success": False, "message": "questions 为空"}, 400)
            return

        server = self.server.parent
        settings = getattr(server, "_settings", None)
        if not settings or not settings.ai_api_key or not settings.ai_api_base:
            _json_response(self, {"success": False, "message": "AI API 未配置，请在桌面端设置中填写 API Key 和地址"}, 400)
            return
        if not settings.ai_model:
            _json_response(self, {"success": False, "message": "AI 模型未选择，请在桌面端设置中选择模型"}, 400)
            return

        # 拼接 Prompt
        from mistake_book.services.llm_validator import build_batch_prompt, validate_batch_response
        user_prompt = build_batch_prompt(questions)

        # 调用 LLM（system + user 分离）
        logger.info(f"批量分析请求: {len(questions)}题, model={settings.ai_model}, base={settings.ai_api_base}")
        try:
            # 推理模型（如 qwen3.6-plus/deepseek-reasoner）需更长时间
            is_reasoner = any(tag in settings.ai_model.lower()
                            for tag in ('reasoner', '3.6', 'o1', 'o3', 'r1'))
            timeout = (settings.ai_timeout or 120) * 2 if is_reasoner else (settings.ai_timeout or 120)
            raw = call_llm_api(
                api_key=settings.ai_api_key,
                api_base=settings.ai_api_base,
                model=settings.ai_model,
                messages=[
                    {"role": "system", "content": BATCH_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=2048,
                timeout=timeout,
            )
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            _json_response(self, {"success": False, "message": f"AI 调用失败: {e}"}, 500)
            return

        # 校检
        result = validate_batch_response(raw, len(questions))
        logger.info(f"批量分析: {len(questions)}题, success={result['success']}, complete={result['complete']}")
        _json_response(self, result)

    def _handle_chat(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if not content_length:
            _json_response(self, {"success": False, "message": "Empty request"}, 400)
            return
        body = self.rfile.read(content_length)
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            _json_response(self, {"success": False, "message": f"数据解析失败: {e}"}, 400)
            return

        messages = data.get("messages", [])
        if not messages:
            _json_response(self, {"success": False, "message": "messages 为空"}, 400)
            return

        server = self.server.parent
        settings = getattr(server, "_settings", None)
        if not settings or not settings.ai_api_key or not settings.ai_api_base:
            _json_response(self, {"success": False, "message": "AI API 未配置，请在桌面端设置中填写 API Key 和地址"}, 400)
            return
        if not settings.ai_model:
            _json_response(self, {"success": False, "message": "AI 模型未选择"}, 400)
            return

        # 插入系统提示
        full_messages = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}] + messages

        try:
            reply = call_llm_api(
                api_key=settings.ai_api_key,
                api_base=settings.ai_api_base,
                model=settings.ai_model,
                messages=full_messages,
                temperature=0.7,
                max_tokens=1024,
                timeout=settings.ai_timeout or 90,
            )
            from mistake_book.services.llm_validator import validate_chat_response
            reply = validate_chat_response(reply)
            _json_response(self, {"success": True, "reply": reply})
        except Exception as e:
            logger.error(f"Chat 调用失败: {e}")
            _json_response(self, {"success": False, "message": f"AI 调用失败: {e}"}, 500)


class MobileUploadServer:

    def __init__(self, images_dir: Path, port: int = 8888, ocr_engine=None, settings=None):
        self.images_dir = images_dir
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.port = port
        self._ocr_engine = ocr_engine
        self._settings = settings
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._qr_png: Optional[bytes] = None
        self._ip = get_local_ip()
        self._pending_queue = queue.Queue()

    @property
    def pending_queue(self) -> queue.Queue:
        return self._pending_queue

    @property
    def url(self) -> str:
        return f"http://{self._ip}:{self.port}"

    def _get_qr_png(self) -> Optional[bytes]:
        if self._qr_png is None:
            self._generate_qr()
        return self._qr_png

    def _generate_qr(self):
        try:
            import qrcode
            from io import BytesIO
            qr = qrcode.QRCode(box_size=8, border=2)
            qr.add_data(self.url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = BytesIO()
            img.save(buf, format="PNG")
            self._qr_png = buf.getvalue()
        except Exception as e:
            logger.warning(f"QR 码生成失败: {e}")

    def get_qr_image(self):
        if self._qr_png is None:
            self._generate_qr()
        return self._qr_png

    def get_ip(self) -> str:
        return self._ip

    def _save_uploaded_file(self, filename: str, data: bytes) -> Optional[Path]:
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            safe_name = f"upload_{timestamp}_{Path(filename).name}"
            dest = self.images_dir / safe_name
            dest.write_bytes(data)
            return dest
        except Exception as e:
            logger.error(f"保存上传文件失败: {e}")
            return None

    def start(self) -> bool:
        if self._running:
            return True
        try:
            self._server = HTTPServer(("0.0.0.0", self.port), UploadHandler)
            self._server.parent = self
            self._server.timeout = 1
            self._thread = threading.Thread(
                target=self._serve_forever, name="MobileUploadServer", daemon=True,
            )
            self._running = True
            self._thread.start()
            logger.info(f"手机上传服务已启动: {self.url}")
            return True
        except OSError as e:
            logger.error(f"启动上传服务失败: {e}")
            self._running = False
            return False

    def _serve_forever(self):
        while self._running:
            try:
                self._server.handle_request()
            except Exception:
                pass

    def stop(self):
        self._running = False
        if self._server:
            try:
                self._server.server_close()
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        logger.info("手机上传服务已停止")

    def is_running(self) -> bool:
        return self._running
