"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import handover, resource

# handover 含 /api/handover/carried 等专用路径，需在通配 /api/{module} 之前注册。
ROUTERS = [handover, resource]
