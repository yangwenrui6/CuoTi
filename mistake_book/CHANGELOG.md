# 更新日志

## v0.2.0 — 手机拍照上传 + 桌面审批 (2026-05-07)

### 新增功能

**手机拍照上传**
- 内嵌 HTTP 服务器（端口 8888），手机同 WiFi 扫码即可访问上传页
- 拍照后自动 OCR 识别文字，填入题目内容
- 支持填写科目、题型、答案、解析、难度后提交到电脑审批
- QR 码对话框展示扫码入口和本机 IP 地址

**桌面审批流程**
- 手机提交的错题进入审批队列，桌面弹窗提示"您有一个新错题"
- 审批对话框展示图片、题目信息，支持通过/拒绝
- 通过后自动入库并刷新管理列表

**AI 分析（实验性）**
- 支持通义千问视觉模型分析题目图片
- API 设置页面（提供商预设、Key 管理、视觉模式）

### 修改文件

| 文件 | 改动 |
|------|------|
| `services/http_upload.py` | 新增：HTTP 上传服务 + OCR + 审批提交 |
| `ui/dialogs/mobile_upload.py` | 新增：QR 码展示对话框 |
| `ui/dialogs/review_pending.py` | 新增：待审批错题审核对话框 |
| `ui/dialogs/api_settings.py` | 新增：AI API 设置页面 |
| `services/ai_analyzer.py` | 新增：AI 分析服务 |
| `main.py` | 集成 HTTP 服务和审批轮询 |
| `config/settings.py` | 新增 AI 配置字段 |
| `services/__init__.py` | 导出新服务 |
| `ui/main_window/window.py` | 工具栏新增"手机上传"按钮 |
| `ui/main_window/controller.py` | 新增手机上传/AI 设置方法 |
| `ui/factories/dialog_factory.py` | 新增对话框工厂方法 |
| `ui/dialogs/add_question/dialog.py` | 支持预加载图片触发 OCR |
| `ui/events/events.py` | 新增图片上传事件 |
