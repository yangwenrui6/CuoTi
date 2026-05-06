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

logger = logging.getLogger(__name__)

MOBILE_PAGE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>错题本 - 添加</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f0f2f5;min-height:100vh;padding:12px}
h2{text-align:center;color:#2c3e50;padding:12px 0 4px;font-size:20px}
.step-label{font-size:11px;color:#95a5a6;text-align:center;margin-bottom:10px}
.card{background:#fff;border-radius:12px;padding:14px;margin-bottom:10px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.upload-zone{border:2px dashed #bdc3c7;border-radius:10px;padding:22px;text-align:center;cursor:pointer}
.upload-zone:active{border-color:#3498db;background:#ebf5fb}
.upload-zone .icon{font-size:36px}
.upload-zone .txt{font-size:14px;color:#2c3e50;margin-top:4px}
.upload-zone .sub{font-size:11px;color:#95a5a6}
.preview-img{width:100%;max-height:180px;object-fit:contain;border-radius:8px;margin-top:8px;display:none}
.recog-row{display:flex;gap:8px;margin-top:10px}
.recog-btn{flex:1;padding:10px;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;text-align:center}
.recog-btn:disabled{opacity:.5;cursor:not-allowed}
.btn-ocr{background:#3498db;color:#fff}
.btn-ocr:active{background:#2980b9}
.recog-status{font-size:12px;color:#7f8c8d;text-align:center;margin-top:6px}
.recog-status.ok{color:#27ae60}
.form-group{margin-bottom:8px}
.form-group label{display:block;font-size:12px;color:#2c3e50;font-weight:500;margin-bottom:3px}
.form-group input,.form-group select,.form-group textarea{width:100%;padding:8px;border:1px solid #dcdfe6;border-radius:6px;font-size:14px;background:#fff}
.form-group textarea{min-height:60px;resize:vertical}
.form-row{display:flex;gap:6px}
.form-row .form-group{flex:1}
.btn{display:block;width:100%;padding:13px;border:none;border-radius:10px;font-size:15px;font-weight:600;cursor:pointer}
.btn-success{background:#27ae60;color:#fff}
.btn-success:active{background:#219a52}
.btn-success:disabled{background:#bdc3c7;cursor:not-allowed}
.toast{position:fixed;top:16px;left:50%;transform:translateX(-50%);padding:12px 24px;border-radius:8px;font-size:14px;color:#fff;z-index:999;display:none}
.toast.ok{background:#27ae60}
.toast.err{background:#e74c3c}
input[type=file]{display:none}
</style>
</head>
<body>
<h2>错题本</h2>
<div class="step-label">拍照 → OCR 识别 → 填写信息 → 提交审批</div>

<div class="card">
  <div class="upload-zone" onclick="document.getElementById('fileInput').click()">
    <div class="icon">📷</div>
    <div class="txt">点击拍照或选择图片</div>
    <div class="sub">支持 JPG/PNG，自动 OCR 识别</div>
  </div>
  <img id="previewImg" class="preview-img">
  <div class="recog-row" id="recogRow" style="display:none">
    <button class="recog-btn btn-ocr" id="ocrBtn" onclick="doOCR()">🔍 OCR 识别</button>
  </div>
  <div class="recog-status" id="recogStatus"></div>
</div>

<div class="card">
  <div class="form-row">
    <div class="form-group"><label>科目</label>
      <select id="subject"><option value="">请选择</option><option value="数学">数学</option><option value="语文">语文</option><option value="英语">英语</option><option value="物理">物理</option><option value="化学">化学</option><option value="生物">生物</option><option value="历史">历史</option><option value="地理">地理</option><option value="政治">政治</option><option value="其他">其他</option></select>
    </div>
    <div class="form-group"><label>题型</label>
      <select id="questionType"><option value="">请选择</option><option value="选择题">选择题</option><option value="填空题">填空题</option><option value="简答题">简答题</option><option value="计算题">计算题</option><option value="判断题">判断题</option><option value="其他">其他</option></select>
    </div>
  </div>
  <div class="form-group"><label>题目内容 (OCR 自动识别)</label><textarea id="content" placeholder="拍照后自动填充..."></textarea></div>
  <div class="form-group"><label>正确答案</label><textarea id="answer" placeholder="填写正确答案"></textarea></div>
  <div class="form-group"><label>解析 / 笔记</label><textarea id="explanation" placeholder="解题思路或笔记(选填)"></textarea></div>
  <div class="form-group"><label>难度: <span id="diffLabel">3</span></label>
    <input type="range" id="difficulty" min="1" max="5" value="3" oninput="document.getElementById('diffLabel').textContent=this.value">
  </div>
  <button class="btn btn-success" id="submitBtn" disabled onclick="submitQuestion()">📤 提交到电脑审批</button>
</div>

<input type="file" id="fileInput" accept="image/*" capture="environment">
<div class="toast" id="toast"></div>

<script>
var currentImagePath='', currentFile=null, ocrDone=false;

document.getElementById('fileInput').addEventListener('change',function(e){
  var f=e.target.files[0]; if(!f)return;
  currentFile=f; ocrDone=false;
  showPreview(f);
  doOCR();
});

function showPreview(f){
  var r=new FileReader(); r.onload=function(e){
    document.getElementById('previewImg').src=e.target.result;
    document.getElementById('previewImg').style.display='block';
    document.getElementById('recogRow').style.display='flex';
  }; r.readAsDataURL(f);
}

function doOCR(){
  if(!currentFile)return;
  document.getElementById('ocrBtn').disabled=true;
  document.getElementById('ocrBtn').textContent='⏳ 识别中...';
  document.getElementById('recogStatus').textContent='⏳ OCR 识别中...';
  document.getElementById('recogStatus').className='recog-status';
  var fd=new FormData(); fd.append('file',currentFile);
  var xhr=new XMLHttpRequest();
  xhr.open('POST','/recognize',true);
  xhr.onload=function(){
    document.getElementById('ocrBtn').disabled=false;
    document.getElementById('ocrBtn').textContent='🔍 OCR 识别';
    if(xhr.status===200){
      var r=JSON.parse(xhr.responseText);
      if(r.success){
        currentImagePath=r.image_path;
        document.getElementById('content').value=r.text||'';
        document.getElementById('recogStatus').textContent='✅ 识别成功 ('+(r.text||'').length+'字)';
        document.getElementById('recogStatus').className='recog-status ok';
        ocrDone=true; updateSubmitBtn();
      }else{
        currentImagePath=r.image_path||'';
        document.getElementById('recogStatus').textContent='⚠️ '+(r.message||'未识别到文字');
        document.getElementById('recogStatus').className='recog-status';
        ocrDone=true; updateSubmitBtn();
      }
    }else{
      document.getElementById('recogStatus').textContent='❌ 识别失败';
      document.getElementById('recogStatus').className='recog-status';
    }
  };
  xhr.onerror=function(){
    document.getElementById('ocrBtn').disabled=false;
    document.getElementById('ocrBtn').textContent='🔍 OCR 识别';
    document.getElementById('recogStatus').textContent='❌ 网络错误';
    document.getElementById('recogStatus').className='recog-status';
  };
  xhr.send(fd);
}

function updateSubmitBtn(){
  var s=document.getElementById('subject').value;
  var t=document.getElementById('questionType').value;
  document.getElementById('submitBtn').disabled=!ocrDone||!currentImagePath||!s||!t;
}
document.getElementById('subject').addEventListener('change',updateSubmitBtn);
document.getElementById('questionType').addEventListener('change',updateSubmitBtn);

function submitQuestion(){
  var btn=document.getElementById('submitBtn');
  var data={
    image_path:currentImagePath,
    subject:document.getElementById('subject').value,
    question_type:document.getElementById('questionType').value,
    content:document.getElementById('content').value,
    answer:document.getElementById('answer').value,
    explanation:document.getElementById('explanation').value,
    difficulty:parseInt(document.getElementById('difficulty').value)
  };
  if(!data.subject||!data.question_type){showToast('请选择科目和题型','err');return;}
  btn.disabled=true; btn.textContent='提交中...';
  var xhr=new XMLHttpRequest();
  xhr.open('POST','/submit',true);
  xhr.setRequestHeader('Content-Type','application/json');
  xhr.onload=function(){
    if(xhr.status===200){
      showToast('✅ 已提交到电脑，等待审批','ok');
      resetForm();
    }else{
      showToast('提交失败','err');
      btn.disabled=false; btn.textContent='📤 提交到电脑审批';
    }
  };
  xhr.onerror=function(){showToast('网络错误','err');btn.disabled=false;btn.textContent='📤 提交到电脑审批';};
  xhr.send(JSON.stringify(data));
}

function resetForm(){
  document.getElementById('previewImg').style.display='none';
  document.getElementById('recogRow').style.display='none';
  document.getElementById('recogStatus').textContent='';
  document.getElementById('recogStatus').className='recog-status';
  document.getElementById('subject').value='';
  document.getElementById('questionType').value='';
  document.getElementById('content').value='';
  document.getElementById('answer').value='';
  document.getElementById('explanation').value='';
  document.getElementById('difficulty').value=3;
  document.getElementById('diffLabel').textContent=3;
  document.getElementById('submitBtn').disabled=true;
  document.getElementById('submitBtn').textContent='📤 提交到电脑审批';
  currentImagePath=''; currentFile=null; ocrDone=false;
}

function showToast(msg,type){
  var t=document.getElementById('toast');
  t.textContent=msg; t.className='toast '+type; t.style.display='block';
  setTimeout(function(){t.style.display='none';},3000);
}
</script>
</body>
</html>"""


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


class UploadHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        logger.debug(f"HTTP: {format % args}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" or path == "/upload":
            self._serve_page()
        elif path == "/qr":
            self._serve_qr()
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
            logger.error(f"解析提交数据失败: {e}, raw: {body[:200]!r}")
            _json_response(self, {"success": False, "message": f"数据解析失败: {e}"}, 400)
            return
        required = ["image_path", "subject", "question_type"]
        missing = [k for k in required if not data.get(k)]
        if missing:
            _json_response(self, {"success": False, "message": f"缺少必填字段: {', '.join(missing)}"}, 400)
            return
        data["submitted_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.server.parent._pending_queue.put(data)
        logger.info(f"收到待审批错题: {data.get('subject')} - {data.get('content', '')[:30]}")
        _json_response(self, {"success": True, "message": "已提交"})


class MobileUploadServer:

    def __init__(self, images_dir: Path, port: int = 8888, ocr_engine=None):
        self.images_dir = images_dir
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.port = port
        self._ocr_engine = ocr_engine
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
