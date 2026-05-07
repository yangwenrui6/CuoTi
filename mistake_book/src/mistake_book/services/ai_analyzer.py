"""AI 分析服务 - 调用远程 API 分析题目图片，返回结构化解析结果"""

import base64
import json
import logging
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# 提供商预设
PROVIDER_PRESETS = {
    "deepseek": {
        "label": "DeepSeek",
        "api_base": "https://api.deepseek.com",
        "model": "deepseek-v4-flash",
        "vision_supported": False,
        "models": [
            "deepseek-v4-flash",
            "deepseek-v4-pro",
            "deepseek-chat",
            "deepseek-reasoner",
        ],
        "tier": "注册送 10 元额度",
    },
    "qwen": {
        "label": "通义千问",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen3.6-plus",
        "vision_supported": True,
        "models": [
            "qwen3.6-plus",
            "qwen3.6-flash",
            "qwen-plus",
            "qwen-max",
            "qwen-vl-plus",
            "qwen-vl-max",
        ],
        "tier": "免费 100w Token / 月",
    },
    "custom": {
        "label": "自定义",
        "api_base": "",
        "model": "",
        "vision_supported": False,
        "models": [],
        "tier": "",
    },
}

# 模型推荐说明，UI 可用来展示
MODEL_TIPS = {
    "qwen3.6-plus": "推理",
    "qwen3.6-flash": "快速",
    "qwen-vl-plus": "视觉",
    "qwen-vl-max": "视觉",
    "deepseek-v4-flash": "推荐",
    "deepseek-v4-pro": "最强",
    "deepseek-chat": "旧版",
    "deepseek-reasoner": "旧推理",
}

SYSTEM_PROMPT_TEXT = """你是一个错题分析助手。用 JSON 返回分析结果，内容简洁。

任务：提取题目、给出答案、分步解题、分析知识点和易错点。

科目: 数学/语文/英语/物理/化学/生物/历史/地理/政治/其他
题型: 选择题/填空题/简答题/计算题/判断题/其他
难度: 1(基础)~5(压轴)

只返回 JSON:
{"subject":"","type":"","content":"","answer":"","explanation":"1. \\n2. ","analysis":"知识点: \\n易错点: ","difficulty":3}"""

SYSTEM_PROMPT_VISION = """你是一位资深学科教师，专门帮学生分析错题。你正在看一张题目图片，请直接分析图片中的题目，用 JSON 格式返回结果。

## 你的任务
1. 从图片中一字不差地提取题目原文（数学公式用 LaTeX，如 $x^2 + 2x - 3 = 0$；化学方程式用 $\\ce{2H2 + O2 -> 2H2O}$）
2. 给出完整正确的解答
3. 分步骤写解题过程，每步一行
4. 指出本题考察的核心知识点和易错点
5. 判断科目、题型和难度

## 科目判断规则
- 含公式、计算、几何图形 → 数学
- 含古文、诗词、阅读理解、字词 → 语文
- 含英文单词、语法、完形填空 → 英语
- 含力学、电学、运动 → 物理
- 含化学方程式、物质性质 → 化学
- 含细胞、遗传、生态 → 生物
- 含朝代、事件、人物 → 历史
- 含地形、气候、经纬度 → 地理
- 含政治、哲学、经济 → 政治
- 无法判断 → 其他

## 难度标准
1 = 基础记忆或套公式
3 = 两步以上推理
5 = 压轴题，需深度分析

## 输出格式（严格遵守，只输出 JSON，不要任何其他文字）
{"subject":"学科","type":"题型","content":"题目原文","answer":"正确答案","explanation":"1. 步骤一\\n2. 步骤二","analysis":"知识点:xxx\\n易错点:xxx","difficulty":3}"""


@dataclass
class AIResult:
    """AI 分析结果"""
    subject: str = ""
    question_type: str = ""
    content: str = ""
    answer: str = ""
    explanation: str = ""
    analysis: str = ""
    difficulty: int = 3
    success: bool = False
    error: str = ""
    elapsed_seconds: float = 0
    raw_response: str = ""


def call_llm_api(api_key: str, api_base: str, model: str,
                 messages: list, temperature: float = 0.1,
                 max_tokens: int = 1024, timeout: int = 90) -> str:
    """调用 OpenAI 兼容 API — 用内置 urllib，无第三方依赖"""
    import json as _json
    import urllib.request

    url = f"{api_base}/chat/completions"
    body = _json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }).encode("utf-8")

    body_kb = len(body) / 1024
    logger.info(f"LLM API 请求, body={body_kb:.0f}KB, timeout={timeout}s")

    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    resp = urllib.request.urlopen(req, timeout=timeout)
    data = _json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


class AIAnalyzer:
    """AI 分析器 - 使用 OpenAI 兼容 API"""

    def __init__(self, settings=None):
        self._settings = settings
        self._client = None

    @property
    def is_configured(self) -> bool:
        if self._settings:
            return bool(self._settings.ai_api_key and self._settings.ai_api_base)
        return False

    def _api_request(self, messages: list, max_tokens: int = 1024) -> str:
        """调用 API — 封装公共函数"""
        return call_llm_api(
            api_key=self._settings.ai_api_key,
            api_base=self._settings.ai_api_base,
            model=self._settings.ai_model,
            messages=messages,
            temperature=0.1,
            max_tokens=max_tokens,
            timeout=min(self._settings.ai_timeout, 60),
        )

    def analyze(self, image_path: Path) -> AIResult:
        """
        分析题目图片 — 视觉优先，失败自动降级到文本模式

        Args:
            image_path: 图片路径

        Returns:
            AIResult: 结构化分析结果
        """
        use_vision = (self._settings and
                      getattr(self._settings, 'ai_vision_enabled', False))

        if use_vision:
            result = self.analyze_vision(image_path)
            if result.success:
                return result
            # 视觉失败 → 降级到 OCR + 文本分析
            logger.info(f"视觉模式失败，降级到 OCR 文本模式: {result.error}")
            result.error = f"视觉: {result.error}\n已自动降级到 OCR 文本模式"

        # 文本模式或降级
        ocr_text = ""
        try:
            from mistake_book.services.ocr_engine import create_ocr_engine
            ocr = create_ocr_engine(async_init=False)
            if ocr and ocr.is_available():
                if hasattr(ocr, 'wait_for_init'):
                    ocr.wait_for_init(timeout=30)
                ocr_text = ocr.recognize(image_path)
        except Exception as e:
            logger.debug(f"前置 OCR 失败: {e}")

        result = self.analyze_text(ocr_text or "(图片文字未能识别)")
        return result

    def analyze_vision(self, image_path: Path) -> AIResult:
        """视觉模式：压缩图片 → 临时文件 → DashScope SDK file://"""
        start = time.time()

        if not self.is_configured:
            return AIResult(success=False, error="AI 未配置",
                            elapsed_seconds=time.time() - start)

        # 压缩大图到临时文件（控制 OSS 上传大小）
        import tempfile
        tmp_path = None
        try:
            from PIL import Image
            img = Image.open(image_path)
            w, h = img.size
            if max(w, h) > 1200:
                ratio = 1200 / max(w, h)
                img = img.resize((int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            img.save(tmp, format="JPEG", quality=80, optimize=True)
            tmp_path = Path(tmp.name)
            tmp.close()
            upload_path = tmp_path
            size_kb = tmp_path.stat().st_size / 1024
            logger.info(f"AI 视觉分析, compressed={size_kb:.0f}KB, orig={image_path}")
        except Exception:
            upload_path = image_path
            size_kb = image_path.stat().st_size / 1024
            logger.info(f"AI 视觉分析(原图), size={size_kb:.0f}KB")

        try:
            from dashscope import MultiModalConversation

            image_uri = f"file://{upload_path.absolute()}"

            response = MultiModalConversation.call(
                api_key=self._settings.get_ai_api_key(),
                model=self._settings.ai_model,
                messages=[{
                    "role": "user",
                    "content": [
                        {"image": image_uri},
                        {"text": SYSTEM_PROMPT_VISION},
                    ]
                }],
            )

            if response.status_code != 200:
                return AIResult(
                    success=False,
                    error=f"API 返回 {response.status_code}: {response.message}",
                    elapsed_seconds=time.time() - start,
                )

            raw = response.output.choices[0].message.content[0]["text"]
            result = self._parse_response(raw)
            result.elapsed_seconds = time.time() - start
            result.success = result.content != ""
            result.raw_response = raw
            if result.success:
                logger.info(f"AI 视觉分析成功, {result.elapsed_seconds:.1f}s")
            else:
                result.error = "AI 返回解析失败"
            return result

        except ImportError:
            return AIResult(success=False, error="请安装 dashscope: pip install dashscope",
                            elapsed_seconds=time.time() - start)
        except Exception as e:
            return self._handle_error(e, time.time() - start)

    def analyze_text(self, text: str) -> AIResult:
        """文本模式：OCR 文字 → AI 分析（兼容所有模型）"""
        start = time.time()

        if not self.is_configured:
            return AIResult(success=False, error="AI 未配置",
                            elapsed_seconds=time.time() - start)

        try:
            logger.info(f"AI 文本分析开始, text_len={len(text)}")

            messages = [
                {"role": "system", "content": SYSTEM_PROMPT_TEXT},
                {"role": "user", "content": f"请分析以下题目:\n\n{text}"},
            ]
            raw = self._api_request(messages)

            result = self._parse_response(raw)
            result.elapsed_seconds = time.time() - start
            result.success = result.content != ""
            result.raw_response = raw
            if result.success:
                logger.info(f"AI 文本分析成功, {result.elapsed_seconds:.1f}s, "
                            f"科目={result.subject}")
            else:
                result.error = "AI 返回解析失败"
            return result

        except Exception as e:
            return self._handle_error(e, time.time() - start)

    def _handle_error(self, exc: Exception, elapsed: float) -> AIResult:
        """统一错误处理"""
        error_msg = str(exc)

        if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            error_msg = f"请求超时，请检查网络或增加超时时间"
        elif "401" in error_msg or "unauthorized" in error_msg.lower():
            error_msg = "API Key 无效，请检查设置"
        elif "403" in error_msg:
            error_msg = "API Key 无权限，请检查账户余额"
        elif "429" in error_msg:
            error_msg = "请求频率过高，请稍后重试"
        elif "connection" in error_msg.lower() or "resolve" in error_msg.lower():
            error_msg = "网络连接失败，请检查网络和 API 地址"
        elif "image_url" in error_msg.lower():
            error_msg = "当前模型不支持视觉模式，请关闭视觉模式或换用支持视觉的模型"

        logger.error(f"AI 分析失败 ({elapsed:.1f}s): {error_msg}")
        return AIResult(success=False, error=error_msg, elapsed_seconds=elapsed)

    def analyze_text_via_ocr(self, image_path: Path) -> AIResult:
        """手机端专用：OCR 提取文字 → AI 文本分析（小 payload，稳定不卡）"""
        start = time.time()
        ocr_text = ""
        try:
            from mistake_book.services.ocr_engine import create_ocr_engine
            ocr = create_ocr_engine(async_init=False)
            if ocr and ocr.is_available():
                if hasattr(ocr, 'wait_for_init'):
                    ocr.wait_for_init(timeout=30)
                ocr_text = ocr.recognize(image_path)
                logger.info(f"OCR 完成, {len(ocr_text)} 字符")
        except Exception as e:
            logger.warning(f"OCR 失败: {e}")

        result = self.analyze_text(ocr_text or "(图片文字未能识别)")
        result.elapsed_seconds = time.time() - start
        return result

    def test_connection(self, provider: str, api_key: str,
                        api_base: str, model: str) -> tuple[bool, str]:
        """
        测试 API 连接

        Args:
            provider: 提供商标识
            api_key: API Key
            api_base: API 地址
            model: 模型名称

        Returns:
            (成功, 消息)
        """
        if not api_key or not api_base:
            return False, "请填写 API Key 和 API 地址"

        try:
            from openai import OpenAI
            client = OpenAI(
                api_key=api_key,
                base_url=api_base,
                timeout=15,
            )
            start = time.time()
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "user", "content": "Hi"},
                ],
                max_tokens=10,
                temperature=0,
            )
            elapsed = time.time() - start
            content = response.choices[0].message.content
            return True, f"连接成功 ({elapsed:.1f}s) 模型: {model}"
        except ImportError:
            return False, "请先安装 openai 包: pip install openai"
        except Exception as e:
            error = str(e)
            if "401" in error or "unauthorized" in error.lower():
                return False, "API Key 无效，请检查"
            elif "403" in error:
                return False, "无权限，请检查账户余额"
            elif "timeout" in error.lower():
                return False, "连接超时，请检查网络或 API 地址"
            else:
                return False, f"连接失败: {error[:100]}"

    @staticmethod
    def _image_to_base64_compressed(image_path: Path, max_size: int = 600) -> Optional[tuple[str, str]]:
        """图片压缩后转 base64，返回 (b64_data, mime_type)"""
        try:
            from PIL import Image
            from io import BytesIO
            img = Image.open(image_path)
            w, h = img.size
            if max(w, h) > max_size:
                ratio = max_size / max(w, h)
                img = img.resize((int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            buf = BytesIO()
            img.save(buf, format="JPEG", quality=50, optimize=True)
            return base64.b64encode(buf.getvalue()).decode(), "image/jpeg"
        except Exception as e:
            logger.error(f"图片压缩失败: {e}，使用原图")
            raw = AIAnalyzer._image_to_base64_raw(image_path)
            if raw:
                return raw, "image/png"
            return None

    @staticmethod
    def _image_to_base64_raw(image_path: Path) -> Optional[str]:
        """原图转 base64（不压缩）"""
        try:
            with open(image_path, "rb") as f:
                return base64.b64encode(f.read()).decode()
        except Exception as e:
            logger.error(f"图片转 base64 失败: {e}")
            return None

    @staticmethod
    def _parse_response(raw: str) -> AIResult:
        """解析 AI 返回的 JSON"""
        # 去除 markdown code block 包裹
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)

        # 尝试提取 JSON
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # 尝试用正则提取 {...}
            import re
            match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group())
                except json.JSONDecodeError:
                    return AIResult()
            else:
                return AIResult()

        return AIResult(
            subject=data.get("subject", ""),
            question_type=data.get("type", ""),
            content=data.get("content", ""),
            answer=data.get("answer", ""),
            explanation=data.get("explanation", ""),
            analysis=data.get("analysis", ""),
            difficulty=data.get("difficulty", 3),
        )


def get_provider_presets() -> dict:
    """获取所有提供商预设"""
    return PROVIDER_PRESETS
