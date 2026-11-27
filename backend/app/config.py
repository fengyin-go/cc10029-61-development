"""运行配置：端口、跨域、运行环境。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    app_name: str = "教学诊改协同台"
    env: str = "local"
    port: int = 8000
    # 当前学期与上一学期：跨学期决议交接只检索上一学期的未办项。
    current_semester: str = "2026-秋季"
    previous_semester: str = "2026-春季"
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]
    )
    page_size_default: int = 20
    page_size_max: int = 200


settings = Settings()
