"""诊改任务领域服务：任务分解、认领、执行、验收，含跨模块关联方案校验。

跨学期交接期间的约束也在这里收口：
- 同一任务同一时间只允许一位实际办理人，重复认领直接拦截；
- 任务被交接单冻结（交接中）时，原认领教师只能通过交接流程提交材料，
  接任教师须在交接完成后才具备继续执行的资格。
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.services.base import BaseModuleService
from app.services.cross_module import check_entity_status
from app.store import store

# 交接冻结态：处于这些状态的交接单会锁定来源任务的常规动作。
FROZEN_HANDOVER_STATUSES = ("待交接", "交接中")


class ImproveTaskService(BaseModuleService):
    MODULE = "improve_task"
    ENTITY = "诊改任务"
    OPERATION_TERM = "认领任务"
    LIST_FIELDS = [
        "任务描述", "承接方案", "执行人员", "起止日期", "验收标准", "督办人员",
        "任务权重", "关联学期", "关联课程", "来源纪要", "原认领教师",
        "来源交接单", "备注说明",
    ]
    REQUIRED_FIELDS = ["任务描述", "承接方案", "执行人员"]
    STATUS_ORDER = ["草稿", "待认领", "执行中", "已验收"]
    ACTION_RULES = {"认领任务": "执行中", "启动执行": "执行中", "申请验收": "已验收"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """创建诊改任务：承接方案引用必须是已审核通过的改进方案。"""
        source_plan = str(values.get("承接方案", "") or "").strip()

        # 尝试解析方案ID引用
        if source_plan.startswith("plan:"):
            plan_id_str = source_plan.split(":", 1)[1]
            try:
                plan_id = int(plan_id_str)
                check_entity_status(
                    "improve_plan", plan_id, ["审核通过"],
                    "诊改任务的承接方案"
                )
            except ValueError:
                pass

        return super().create_entry(values)

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """执行动作，含状态推进约束、单办理人约束与交接冻结约束。"""
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        handover = self._active_handover(entry_id)
        if handover is not None:
            return None, (
                f"{self.ENTITY} {entry_id} 正在交接（交接单 {handover['id']}：{handover['status']}），"
                "交接期间同一任务只允许一位实际办理人，常规动作已冻结；"
                "请由原认领教师提交交接材料，完成后接任教师再继续执行"
            )

        # 认领任务：同一任务只允许一位实际办理人，上学期遗留项须走跨学期交接。
        if action == "认领任务":
            # 上一学期遗留任务已有人认领时，旁人不能直接抢领，必须走跨学期交接；
            # 本学期的接续待办（带来源交接单）由接任教师直接领用，不受此限。
            is_legacy = entry.get("关联学期") == settings.previous_semester
            if (
                is_legacy
                and not entry.get("来源交接单")
                and entry.get("原认领教师")
                and str(entry.get("执行人员", "")).strip() != str(entry.get("原认领教师", "")).strip()
            ):
                return None, (
                    f"{self.ENTITY} {entry_id} 原由{entry['原认领教师']}认领，"
                    "请通过跨学期交接生成接续待办后再办理"
                )
            if entry.get("status") not in ("待认领", "草稿"):
                return None, f"{self.ENTITY} {entry_id} 当前状态为'{entry.get('status')}'，不可认领"
            if not str(entry.get("执行人员") or "").strip():
                return None, f"{self.ENTITY} {entry_id} 缺少执行人员，无法认领；同一任务只允许一位实际办理人"

        # 申请验收：必须已在执行中
        if action == "申请验收":
            if entry.get("status") != "执行中":
                return None, f"{self.ENTITY} {entry_id} 当前状态为'{entry.get('status')}'，必须先执行再申请验收"

        return super().run_action(entry_id, action)

    @staticmethod
    def _active_handover(task_id: int) -> dict[str, Any] | None:
        """返回锁定该任务的未完成交接单；没有则返回 None。"""
        for handover in store.rows("handover"):
            if int(handover.get("来源任务", 0)) == task_id and handover.get("status") in FROZEN_HANDOVER_STATUSES:
                return handover
        return None
