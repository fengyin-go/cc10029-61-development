"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.seed import SEED_ROWS

# 跨学期交接需要在既有模块上补齐的字段；老数据按当前学期/空值兜底，保持兼容。
_SEMANTIC_DEFAULTS: dict[str, dict[str, str]] = {
    "review_meeting": {
        "关联学期": settings.current_semester,
        "关联课程": "",
        "原认领教师": "",
    },
    "improve_task": {
        "关联学期": settings.current_semester,
        "关联课程": "",
        "来源纪要": "",
        "原认领教师": "",
        "来源交接单": "",
    },
}


class Store:
    def __init__(self) -> None:
        self._tables: dict[str, list[dict[str, Any]]] = {
            name: [dict(row) for row in rows] for name, rows in SEED_ROWS.items()
        }
        # 跨学期交接单独立成表，由 handover 领域服务管理。
        self._tables.setdefault("handover", [])
        for module, defaults in _SEMANTIC_DEFAULTS.items():
            for row in self._tables.get(module, []):
                for field, default in defaults.items():
                    row.setdefault(field, default)

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def overview(self) -> dict[str, object]:
        modules: list[dict[str, object]] = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append({
                "name": name,
                "created": len(rows),
                "pending": sum(1 for row in rows if row.get("pending")),
                "abnormal": sum(1 for row in rows if row.get("abnormal")),
            })
        cards = [
            {"label": "业务模块", "value": len(modules)},
            {"label": "今日新增", "value": sum(int(item["created"]) for item in modules)},
            {"label": "待处理", "value": sum(int(item["pending"]) for item in modules)},
            {"label": "异常量", "value": sum(int(item["abnormal"]) for item in modules)},
        ]
        return {"cards": cards, "modules": modules}


store = Store()
