"""跨学期决议交接领域服务。

面向新任教师/教研室的核心入口：
1. 检索上一学期遗留的未办决议任务（可按原会期、课程筛选）；
2. 凭原决议生成接续待办（交接单），把原会期与本次接续请求关联；
3. 交接期间冻结来源任务，同一任务只允许一位实际办理人；
4. 冲突场景下明确区分：原认领教师还能否提交本阶段交接材料，
   接任教师是否已经具备继续执行的资格。

注意：上一学期已结案（任务已验收）的纪要不进入交接检索，
仍由复盘会议模块按原会期正常调阅。
"""
from __future__ import annotations

from typing import Any

from app.config import settings
from app.services.base import BaseModuleService
from app.store import store

# 交接单尚未结案、仍锁定来源任务的状态。
ACTIVE_STATUSES = ("待交接", "交接中")
# 任务被视为已结案、不再参与交接检索的状态。
TASK_CLOSED_STATUSES = ("已验收", "已交接")


def parse_ref(ref: str | None, prefix: str) -> int | None:
    """解析 meeting:101 / handover:7 这类跨模块引用，返回实体 id。"""
    if not ref or not str(ref).startswith(f"{prefix}:"):
        return None
    try:
        return int(str(ref).split(":", 1)[1])
    except (IndexError, ValueError):
        return None


class HandoverService(BaseModuleService):
    MODULE = "handover"
    ENTITY = "交接单"
    OPERATION_TERM = "提交交接材料"
    LIST_FIELDS = [
        "关联学期", "关联课程", "原纪要", "来源任务", "原认领教师",
        "接任教师", "交接材料", "接续任务", "备注说明",
    ]
    REQUIRED_FIELDS = ["来源任务", "接任教师"]
    STATUS_ORDER = ["待交接", "交接中", "已完成", "已取消"]
    ACTION_RULES = {
        "提交交接材料": "交接中",
        "完成交接": "已完成",
        "取消交接": "已取消",
    }
    NEGATIVE_ACTIONS = ["取消交接"]

    # ------------------------------------------------------------------
    # 检索：上一学期遗留未办项
    # ------------------------------------------------------------------
    def search_carried(
        self,
        *,
        course: str | None = None,
        meeting_id: int | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """检索上一学期的未办决议任务，并附带交接冲突与办理资格信息。

        筛选规则：
        - 只取上一学期（settings.previous_semester）的诊改任务；
        - 已验收/已交接的结案项排除，其原纪要仍可在复盘会议模块调阅；
        - 可按关联课程、原纪要 id、任务状态、关键词进一步过滤。
        """
        items: list[dict[str, Any]] = []
        for task in store.rows("improve_task"):
            if task.get("关联学期") != settings.previous_semester:
                continue
            if task.get("status") in TASK_CLOSED_STATUSES:
                continue
            meeting = self._source_meeting(task)
            if meeting_id is not None and (meeting is None or int(meeting.get("id", 0)) != meeting_id):
                continue
            if course and course.casefold() not in str(task.get("关联课程", "")).casefold():
                continue
            if status and task.get("status") != status:
                continue
            if keyword:
                haystack = " ".join(str(task.get(f, "")) for f in (
                    "任务描述", "承接方案", "关联课程", "执行人员", "原认领教师", "备注说明"
                ))
                if keyword.casefold() not in haystack.casefold():
                    continue
            items.append(self._enrich(task, meeting))

        total = len(items)
        start = (page - 1) * size
        return items[start:start + size], total

    def _source_meeting(self, task: dict[str, Any]) -> dict[str, Any] | None:
        meeting_id = parse_ref(task.get("来源纪要"), "meeting")
        if meeting_id is None:
            return None
        return store.find("review_meeting", meeting_id)

    def _active_handover(self, task_id: int) -> dict[str, Any] | None:
        for handover in store.rows("handover"):
            if int(handover.get("来源任务", 0)) == task_id and handover.get("status") in ACTIVE_STATUSES:
                return handover
        return None

    def _finished_handover(self, task_id: int) -> dict[str, Any] | None:
        for handover in store.rows("handover"):
            if int(handover.get("来源任务", 0)) == task_id and handover.get("status") == "已完成":
                return handover
        return None

    def _enrich(self, task: dict[str, Any], meeting: dict[str, Any] | None) -> dict[str, Any]:
        """组装检索结果：原会期信息 + 交接状态 + 办理资格判定。"""
        active = self._active_handover(int(task["id"]))
        finished = self._finished_handover(int(task["id"]))
        handover = active or finished

        view = dict(task)
        view.update({
            "原会期": (
                f"{meeting.get('关联学期', '')} {meeting.get('召开日期', '')}"
                if meeting else task.get("关联学期", "")
            ),
            "会议主题": meeting.get("会议主题", "") if meeting else "",
            "原纪要状态": meeting.get("status", "") if meeting else "",
            "交接单": handover["id"] if handover else None,
            "交接单状态": handover.get("status") if handover else "",
            "接任教师": handover.get("接任教师", "") if handover else "",
            "交接材料": handover.get("交接材料", "") if handover else "",
            "接续任务": handover.get("接续任务", "") if handover else "",
        })

        if active is not None:
            # 交接进行中：有原认领教师时其仍可提交本阶段材料；无人认领项则没有原人可交材料。
            has_owner = bool(active.get("原认领教师"))
            view["资格阶段"] = "交接中-原人可提交材料" if has_owner else "交接中-无人认领可直接办结"
            view["原人可提交材料"] = has_owner
            view["接任人可继续执行"] = False
            if has_owner:
                view["办理资格提示"] = (
                    f"交接单 {active['id']} 进行中（{active['status']}）："
                    f"原认领教师{active.get('原认领教师')}仍可提交本阶段交接材料；"
                    f"接任教师{active.get('接任教师')}须等交接完成后才具备继续执行资格"
                )
            else:
                view["办理资格提示"] = (
                    f"交接单 {active['id']} 进行中（{active['status']}）：该遗留项无人认领，"
                    "无原人交接材料环节，可直接完成交接，由接任教师接续执行"
                )
        elif finished is not None:
            # 交接已完成：接任人取得资格，到诊改任务模块领用接续待办。
            view["资格阶段"] = "已完成-接任可执行"
            view["原人可提交材料"] = False
            view["接任人可继续执行"] = True
            view["办理资格提示"] = (
                f"交接单 {finished['id']} 已完成：接任教师{finished.get('接任教师')}"
                f"已具备继续执行资格，请到诊改任务模块领用接续待办"
                f"（{finished.get('接续任务') or '待生成'}）"
            )
        else:
            view["资格阶段"] = "未发起交接"
            view["原人可提交材料"] = bool(task.get("原认领教师"))
            view["接任人可继续执行"] = False
            owner = task.get("原认领教师") or "（无人认领）"
            view["办理资格提示"] = (
                f"尚未发起交接：当前由{owner}办理，可凭原决议生成接续待办"
            )
        return view

    # ------------------------------------------------------------------
    # 生成接续待办（创建交接单）
    # ------------------------------------------------------------------
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing

        try:
            task_id = int(str(values["来源任务"]).strip())
        except ValueError:
            return None, ["来源任务"]

        task = store.find("improve_task", task_id)
        if task is None:
            raise ValueError(f"交接失败：来源诊改任务 {task_id} 不存在")
        if task.get("关联学期") != settings.previous_semester:
            raise ValueError(
                f"交接失败：任务 {task_id} 属于{task.get('关联学期') or '未知学期'}，"
                f"跨学期交接只受理上一学期（{settings.previous_semester}）的遗留项"
            )
        if task.get("status") in TASK_CLOSED_STATUSES:
            raise ValueError(f"交接失败：任务 {task_id} 已结案（{task.get('status')}），无需交接")

        # 同一任务同一时间只允许一位实际办理人：存在未完成交接单则拒绝重复发起。
        active = self._active_handover(task_id)
        if active is not None:
            raise ValueError(
                f"交接冲突：任务 {task_id} 已有进行中的交接单 {active['id']}（{active['status']}），"
                "交接期间同一任务只允许一位实际办理人"
            )

        meeting = self._source_meeting(task)
        if meeting is None:
            raise ValueError(f"交接失败：任务 {task_id} 缺少可回查的原决议纪要，不能凭空白决议发起交接")

        successor = str(values["接任教师"]).strip()
        if task.get("原认领教师") and successor == str(task["原认领教师"]).strip():
            raise ValueError("交接失败：接任教师与原认领教师相同，无需跨学期交接")

        rows = store.rows("handover")
        handover_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
        handover = {
            "id": handover_id,
            "关联学期": settings.previous_semester,
            "关联课程": task.get("关联课程", ""),
            "原纪要": task.get("来源纪要", ""),
            "来源任务": task_id,
            "原认领教师": task.get("原认领教师", ""),
            "接任教师": successor,
            "交接材料": "",
            "接续任务": "",
            "备注说明": str(values.get("备注说明", "") or ""),
            "status": "待交接",
            "pending": True,
            "abnormal": False,
        }
        rows.append(handover)
        # 在来源任务上留痕，便于诊改任务列表识别冻结来源。
        task["来源交接单"] = f"handover:{handover_id}"
        return handover, []

    # ------------------------------------------------------------------
    # 交接流转：提交材料 / 完成交接 / 取消
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str, remark: str | None = None) -> tuple[dict[str, Any] | None, str]:
        handover = store.find("handover", entry_id)
        if handover is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "提交交接材料":
            if handover["status"] not in ACTIVE_STATUSES:
                return None, f"交接单 {entry_id} 当前状态为'{handover['status']}'，不可再提交交接材料"
            if not handover.get("原认领教师"):
                return None, f"交接单 {entry_id} 的来源任务无人认领，没有原人交接材料环节，可直接完成交接"
            material = (remark or "").strip()
            if not material:
                return None, "提交交接材料必须附上本阶段交接说明（remark）"
            handover["交接材料"] = material
            handover["status"] = "交接中"
            return handover, "交接材料已登记，等待教研室完成交接"

        if action == "完成交接":
            # 有原认领教师：必须先提交材料进入交接中；无人认领项：可从待交接直接办结。
            if handover.get("原认领教师") and handover["status"] != "交接中":
                return None, (
                    f"交接单 {entry_id} 当前状态为'{handover['status']}'，"
                    "必须先由原认领教师提交交接材料，才能完成交接"
                )
            if not handover.get("原认领教师") and handover["status"] not in ACTIVE_STATUSES:
                return None, f"交接单 {entry_id} 当前状态为'{handover['status']}'，不可完成交接"
            new_task = self._create_continuation_task(handover)
            handover["接续任务"] = f"task:{new_task['id']}"
            handover["status"] = "已完成"
            handover["pending"] = False

            # 来源任务正式结案为「已交接」，解除冻结并与本学期原生任务区分开。
            source = store.find("improve_task", int(handover["来源任务"]))
            if source is not None:
                source["status"] = "已交接"
                source["pending"] = False
            return handover, (
                f"交接完成：已生成本学期接续待办（诊改任务 {new_task['id']}），"
                f"接任教师{handover['接任教师']}可到诊改任务模块领用"
            )

        if action == "取消交接":
            if handover["status"] not in ACTIVE_STATUSES:
                return None, f"交接单 {entry_id} 当前状态为'{handover['status']}'，不可取消"
            source = store.find("improve_task", int(handover["来源任务"]))
            if source is not None and source.get("来源交接单") == f"handover:{entry_id}":
                source["来源交接单"] = ""
            handover["status"] = "已取消"
            handover["pending"] = False
            handover["abnormal"] = True
            return handover, "交接单已取消，来源任务解除冻结"

        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

    def _create_continuation_task(self, handover: dict[str, Any]) -> dict[str, Any]:
        """凭原决议在本学期生成接续待办，原会期与接续请求通过交接单关联。"""
        source = store.find("improve_task", int(handover["来源任务"]))
        meeting_id = parse_ref(handover.get("原纪要"), "meeting")
        meeting = store.find("review_meeting", meeting_id) if meeting_id is not None else None

        task_rows = store.rows("improve_task")
        new_id = max((int(r.get("id", 0)) for r in task_rows), default=0) + 1
        new_task = {
            "id": new_id,
            "任务描述": (
                f"【接续】{source.get('任务描述', '').replace(' [meeting:', '（原会期）[meeting:')}"
                if source else f"跨学期接续待办 [handover:{handover['id']}]"
            ),
            "承接方案": source.get("承接方案", "") if source else "",
            # 接任教师已预置为执行人员，领用（认领）后即成为唯一实际办理人。
            "执行人员": handover["接任教师"],
            "起止日期": "",
            "验收标准": source.get("验收标准", "") if source else "",
            "督办人员": source.get("督办人员", "") if source else "",
            "任务权重": source.get("任务权重", "") if source else "",
            "备注说明": (
                f"由交接单 {handover['id']} 接续生成，原会期："
                f"{handover.get('关联学期')} {meeting.get('召开日期', '') if meeting else ''}"
            ),
            "status": "待认领",
            "pending": True,
            "abnormal": False,
            "关联学期": settings.current_semester,
            "关联课程": handover.get("关联课程", ""),
            "来源纪要": handover.get("原纪要", ""),
            # 保留原认领教师仅供回查；实际办理以执行人员（接任教师）为准。
            "原认领教师": handover.get("原认领教师", ""),
            "来源交接单": f"handover:{handover['id']}",
        }
        task_rows.append(new_task)
        return new_task
