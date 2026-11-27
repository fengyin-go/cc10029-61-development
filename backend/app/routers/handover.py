"""跨学期决议交接专用路由。

通用资源路由只负责标准化 CRUD/动作；交接检索的筛选语义、
创建时的冲突状态码以及动作携带的交接材料（remark）在这里收口，
避免把业务判断塞进通用路由层。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services.handover import HandoverService

router = APIRouter(prefix="/api/handover", tags=["跨学期交接"])
service = HandoverService()


@router.get("/carried", response_model=PageResult[dict])
def search_carried(
    course: str | None = Query(default=None, description="按关联课程筛选"),
    meeting_id: int | None = Query(default=None, description="按原会期（纪要 id）筛选"),
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None, description="按来源任务当前状态筛选"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    """检索上一学期遗留的未办决议项（已结案纪要不返回）。"""
    items, total = service.search_carried(
        course=course,
        meeting_id=meeting_id,
        keyword=keyword,
        status=status,
        page=page,
        size=size,
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.post("", response_model=ActionResult)
def create_handover(payload: EntryPayload) -> ActionResult:
    """凭原决议生成接续待办（创建交接单）。"""
    try:
        entry, missing = service.create_entry(payload.values)
    except ValueError as exc:
        # 交接冲突、跨学期校验失败等业务冲突统一以 409 返回，便于前端区分。
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="接续待办已生成，来源任务进入交接冻结", entry=entry)


@router.post("/{entry_id}/actions", response_model=ActionResult)
def handover_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    """交接动作：提交交接材料（remark 即材料说明）、完成交接、取消交接。"""
    try:
        entry, message = service.run_action(entry_id, payload.action.strip(), payload.remark)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ActionResult(ok=entry is not None, message=message, entry=entry)
