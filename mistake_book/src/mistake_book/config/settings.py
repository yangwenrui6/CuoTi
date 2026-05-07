"""动态配置管理"""

from dataclasses import dataclass, field
from typing import Dict, Any
import json
from pathlib import Path


@dataclass
class Settings:
    """应用配置"""
    theme: str = "light"
    database_path: str = ""
    backup_enabled: bool = True
    backup_interval_days: int = 7
    ocr_engine: str = "paddleocr"  # paddleocr / easyocr

    # AI 配置
    ai_provider: str = "deepseek"
    ai_api_key: str = ""
    ai_api_base: str = ""
    ai_model: str = ""
    ai_timeout: int = 90
    ai_vision_enabled: bool = False

    # 复习算法参数
    review_algorithm_params: Dict[str, Any] = field(default_factory=lambda: {
        "easy_bonus": 1.3,
        "interval_modifier": 1.0,
        "max_interval": 365
    })

    @classmethod
    def load(cls, config_path: Path) -> "Settings":
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return cls(**data)
        return cls()

    def save(self, config_path: Path):
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(self.__dict__, f, indent=2, ensure_ascii=False)
