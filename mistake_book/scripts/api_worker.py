"""独立进程 API 调用脚本 — 由 QProcess 启动，避免 PyQt6 SSL 限制"""
import sys, json, base64, time
from pathlib import Path

def main():
    try:
        args = json.loads(sys.argv[1])
        image_path = args["image_path"]
        api_key = args["api_key"]
        api_base = args["api_base"]
        model = args["model"]
        prompt_mode = args.get("mode", "vision")  # vision or text
        ocr_text = args.get("ocr_text", "")
        timeout = args.get("timeout", 120)

        import urllib.request

        if prompt_mode == "text" and ocr_text:
            messages = [
                {"role": "system", "content": '你是错题分析助手。用 JSON 返回：{"subject":"","type":"","content":"","answer":"","explanation":"","analysis":"","difficulty":3}'},
                {"role": "user", "content": f"请分析以下题目:\n\n{ocr_text}"},
            ]
        else:
            # Vision mode: 读取并编码图片（不压缩，让千问服务端处理 max_pixels）
            with open(image_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode()
            # 根据扩展名判断 MIME
            ext = Path(image_path).suffix.lower()
            mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
            mime = mime_map.get(ext, "image/jpeg")

            messages = [
                {"role": "system", "content": '你是错题分析助手。看图片用 JSON 返回：{"subject":"","type":"","content":"","answer":"","explanation":"","analysis":"","difficulty":3}'},
                {"role": "user", "content": [
                    {"type": "image_url", "image_url": {
                        "url": f"data:{mime};base64,{img_b64}",
                        "max_pixels": 602112  # 千问服务端自动缩放到 ~768 视觉 token
                    }},
                    {"type": "text", "text": "请分析这道题目"},
                ]},
            ]

        body = json.dumps({
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 512,
        }).encode("utf-8")

        url = f"{api_base}/chat/completions"
        req = urllib.request.Request(url, data=body, headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })
        resp = urllib.request.urlopen(req, timeout=timeout)
        data = json.loads(resp.read().decode("utf-8"))
        raw = data["choices"][0]["message"]["content"]
        print(json.dumps({"success": True, "raw": raw}))
    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}))

if __name__ == "__main__":
    main()
