"""启动脚本 — 自动使用 Python 3.12 + venv312"""

import os
# PaddlePaddle 3.3.1 + oneDNN 有兼容性 bug，必须在 import 任何 paddle 之前禁用
os.environ['FLAGS_use_onednn'] = '0'

import sys
import subprocess
from pathlib import Path

_PROJECT_DIR = Path(__file__).parent
_VENV_PYTHON = _PROJECT_DIR / "venv312" / "Scripts" / "python.exe"


def _relaunch():
    """用 venv312 重新启动自身，继承所有命令行参数"""
    args = [str(_VENV_PYTHON), __file__] + sys.argv[1:]
    sys.exit(subprocess.call(args))


def main():
    # 检查是否已在正确环境中运行
    if _VENV_PYTHON.exists():
        current_exe = Path(sys.executable).resolve()
        target_exe = _VENV_PYTHON.resolve()
        if current_exe != target_exe:
            print(f"[run.py] 切换到 {_VENV_PYTHON.name} ...")
            _relaunch()

    # 添加 src 目录到 Python 路径
    src_path = _PROJECT_DIR / "src"
    sys.path.insert(0, str(src_path))

    from mistake_book.main import main as app_main
    app_main()


if __name__ == "__main__":
    main()
