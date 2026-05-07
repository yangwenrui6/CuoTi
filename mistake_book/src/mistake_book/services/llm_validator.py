"""LLM 批量分析返回结果校验"""

import json
import re
import logging
from typing import Any

logger = logging.getLogger(__name__)

SUBJECTS = {"数学", "语文", "英语", "物理", "化学", "生物", "历史", "地理", "政治", "其他"}
TYPES = {"选择题", "填空题", "简答题", "计算题", "判断题", "其他"}


def validate_batch_response(raw_text: str, question_count: int) -> dict:
    """
    校验 LLM 批量返回结果

    Returns:
        {
            "success": bool,       # 是否至少有一题 valid
            "complete": bool,      # 是否全部通过且题数相等
            "results": [
                {"index": int, "valid": bool, "data": dict|None,
                 "issues": [str], "raw_text": str|None}
            ]
        }
    """
    results = []
    issues_all = []

    # 1. JSON 解析
    parsed = _try_parse_json(raw_text)
    if parsed is None:
        return _all_fail(question_count, raw_text, ["JSON 解析失败"])

    # 2. 数组校验
    if not isinstance(parsed, list):
        parsed = [parsed]

    # 3. 长度校验: 多了截断, 少了补位
    if len(parsed) > question_count:
        parsed = parsed[:question_count]
    elif len(parsed) < question_count:
        for i in range(len(parsed), question_count):
            parsed.append({"index": i + 1})

    # 4. 逐题校验
    for i, item in enumerate(parsed):
        idx = i + 1  # 1-indexed
        item_issues = []
        if not isinstance(item, dict):
            results.append(_fail(idx, str(item), ["非 JSON 对象"]))
            issues_all.extend(item_issues)
            continue

        # 逐字段
        subject = _str(item.get("subject", ""))
        qtype = _str(item.get("type", ""))
        content = _str(item.get("content", ""))
        answer = _str(item.get("answer", ""))
        explanation = _str(item.get("explanation", ""))
        analysis = _str(item.get("analysis", ""))
        difficulty = item.get("difficulty", 3)

        # subject — 允许近义词
        _subject_aliases = {"其它": "其他", "语文": "语文", "数学": "数学"}
        if not subject:
            item_issues.append("subject 为空")
        elif subject not in SUBJECTS:
            # 尝试映射别名
            mapped = _subject_aliases.get(subject, "")
            if mapped in SUBJECTS:
                subject = mapped
            elif len(subject) <= 1:
                item_issues.append(f"subject '{subject}' 不在枚举中")
            # 超过1字的新科目宽容接受（如 AI 返回了不在列表的学科名）

        # type
        if not qtype:
            item_issues.append("type 为空")
        elif qtype not in TYPES and len(qtype) <= 2:
            item_issues.append(f"type '{qtype}' 不在枚举中")

        # answer — 只拒绝真正为空的
        if not answer:
            item_issues.append("answer 为空")

        # difficulty
        try:
            difficulty = int(difficulty)
            if difficulty < 1 or difficulty > 5:
                difficulty = 3
        except (ValueError, TypeError):
            difficulty = 3

        # 始终返回 data，即使有警告（移动端可按需展示）
        valid = len(item_issues) == 0
        results.append({
            "index": item.get("index", idx),
            "valid": valid,
            "data": {
                "subject": subject,
                "type": qtype,
                "content": content,
                "answer": answer,
                "explanation": explanation,
                "analysis": analysis,
                "difficulty": difficulty,
            },
            "issues": item_issues,
        })
        issues_all.extend(item_issues)

    complete = all(r["valid"] for r in results) and len(parsed) == question_count
    success = any(r["valid"] for r in results)

    return {"success": success, "complete": complete, "results": results}


def validate_chat_response(raw_text: str) -> str:
    """清理 AI 对话回复"""
    text = raw_text.strip()
    # 如果 LLM 不小心返回了 JSON，提取纯文本
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj.get("reply", obj.get("message", text))
        if isinstance(obj, list):
            return "\n".join(_str(x) for x in obj)
    except (json.JSONDecodeError, ValueError):
        pass
    return text


def build_batch_prompt(questions: list) -> str:
    """
    拼接批量分析 Prompt

    Args:
        questions: [{"index": 1, "ocr_text": "..."}, ...]
    """
    blocks = []
    for q in questions:
        idx = q.get("index", "?")
        text = q.get("ocr_text", "")
        blocks.append(f"【题{idx}】\n{text}\n【/题{idx}】")

    return (
        "请分析以下 {n} 道题目：\n\n"
        "{blocks}"
    ).format(n=len(questions), blocks="\n\n".join(blocks))


# ── helpers ──

def _try_parse_json(text: str) -> Any:
    """尝试解析 JSON，失败返回 None"""
    text = text.strip()
    # 移除 markdown 代码块包裹
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试修复截断的 JSON: 补全缺失的括号
        for fix in ["]", "}]", '"}]', '"}]\n]']:
            try:
                return json.loads(text + fix)
            except json.JSONDecodeError:
                continue
        return None


def _str(v) -> str:
    return str(v).strip() if v else ""


def _fail(index: int, raw_text: str, issues: list) -> dict:
    return {"index": index, "valid": False, "data": None, "issues": issues, "raw_text": raw_text}


def _all_fail(count: int, raw_text: str, issues: list) -> dict:
    return {
        "success": False,
        "complete": False,
        "results": [_fail(i + 1, raw_text, issues) for i in range(count)],
    }
