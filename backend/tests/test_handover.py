"""跨学期决议交接业务测试。

覆盖：
- 上一学期未办项检索（会期/课程筛选、已结案与本学期任务排除、同名课程区分）；
- 凭原决议生成接续待办，原会期与接续请求关联；
- 交接冻结、单办理人冲突、办理资格判定（原人可提交材料 vs 接任人可执行）；
- 完成交接生成本学期接续任务并在诊改任务模块领用；
- 原纪要回查仍显示当时认领教师。
"""
import pytest

from app.config import settings
from app.services.handover import HandoverService
from app.services.improve_task import ImproveTaskService
from app.services.review_meeting import ReviewMeetingService
from app.store import store


def clear_relevant():
    for name in ("handover", "improve_task", "review_meeting"):
        store.rows(name).clear()


def make_meeting(meeting_id: int, course: str, owner: str) -> dict:
    rows = store.rows("review_meeting")
    rows.append({
        "id": meeting_id,
        "status": "已分发",
        "pending": False,
        "abnormal": False,
        "会议主题": f"{course}期末复盘",
        "参会人员": "教研室全体",
        "召开日期": "2026-06-28",
        "决议事项": f"{course}整改任务",
        "分歧观点": "",
        "记录人员": "教研室主任",
        "下次会议": "2026-09-05",
        "备注说明": "",
        "关联学期": settings.previous_semester,
        "关联课程": course,
        "原认领教师": owner,
    })
    return rows[-1]


def make_task(
    task_id: int,
    *,
    semester: str,
    course: str,
    status: str,
    owner: str = "",
    meeting_id: int | None = None,
) -> dict:
    rows = store.rows("improve_task")
    rows.append({
        "id": task_id,
        "status": status,
        "pending": status != "已验收",
        "abnormal": False,
        "任务描述": f"{course}整改任务 #{task_id}",
        "承接方案": f"{course}改进方案",
        "执行人员": owner,
        "起止日期": "2026-05-10",
        "验收标准": "通过教研室验收",
        "督办人员": "教研室主任",
        "任务权重": "高",
        "备注说明": "",
        "关联学期": semester,
        "关联课程": course,
        "来源纪要": f"meeting:{meeting_id}" if meeting_id is not None else "",
        "原认领教师": owner,
        "来源交接单": "",
    })
    return rows[-1]


class TestCrossSemesterSearch:
    def setup_method(self):
        clear_relevant()
        self.svc = HandoverService()
        make_meeting(201, "数据结构", "方明")
        make_meeting(202, "高等数学", "")
        make_meeting(203, "大学英语", "赵敏")
        # 上学期：两项未办 + 一项已结案
        make_task(301, semester=settings.previous_semester, course="数据结构",
                  status="执行中", owner="方明", meeting_id=201)
        make_task(302, semester=settings.previous_semester, course="高等数学",
                  status="待认领", owner="", meeting_id=202)
        make_task(303, semester=settings.previous_semester, course="大学英语",
                  status="已验收", owner="赵敏", meeting_id=203)
        # 本学期同名课程原生任务，必须与上学期遗留项区分
        make_task(304, semester=settings.current_semester, course="数据结构",
                  status="待认领", owner="")

    def test_only_previous_semester_unfinished_returned(self):
        items, total = self.svc.search_carried()
        assert total == 2
        assert {row["id"] for row in items} == {301, 302}

    def test_closed_case_and_current_semester_excluded(self):
        items, _ = self.svc.search_carried()
        ids = {row["id"] for row in items}
        assert 303 not in ids  # 已结案
        assert 304 not in ids  # 本学期原生

    def test_filter_by_meeting_and_course(self):
        assert [r["id"] for r in self.svc.search_carried(meeting_id=201)[0]] == [301]
        assert [r["id"] for r in self.svc.search_carried(course="数据结构")[0]] == [301]
        assert self.svc.search_carried(course="数据结构", meeting_id=202)[1] == 0

    def test_same_named_course_distinguished_by_semester(self):
        carried = self.svc.search_carried(course="数据结构")[0]
        assert len(carried) == 1
        assert carried[0]["关联学期"] == settings.previous_semester
        current_tasks = [
            t for t in store.rows("improve_task")
            if t["关联课程"] == "数据结构" and t["关联学期"] == settings.current_semester
        ]
        assert len(current_tasks) == 1 and current_tasks[0]["id"] == 304

    def test_closed_meeting_still_readable_by_original_session(self):
        meeting = store.find("review_meeting", 203)
        assert meeting is not None and meeting["关联学期"] == settings.previous_semester
        assert meeting["原认领教师"] == "赵敏"

    def test_result_carries_original_session_and_eligibility(self):
        row = self.svc.search_carried(meeting_id=201)[0][0]
        assert settings.previous_semester in row["原会期"]
        assert row["会议主题"] == "数据结构期末复盘"
        assert row["资格阶段"] == "未发起交接"
        assert row["原人可提交材料"] is True
        assert row["接任人可继续执行"] is False


class TestHandoverLifecycle:
    def setup_method(self):
        clear_relevant()
        self.svc = HandoverService()
        self.task_svc = ImproveTaskService()
        make_meeting(201, "数据结构", "方明")
        make_task(301, semester=settings.previous_semester, course="数据结构",
                  status="执行中", owner="方明", meeting_id=201)
        make_task(304, semester=settings.current_semester, course="数据结构",
                  status="待认领", owner="")

    def test_create_handover_links_original_session(self):
        handover, missing = self.svc.create_entry({"来源任务": "301", "接任教师": "周敏"})
        assert missing == []
        assert handover["原纪要"] == "meeting:201"
        assert handover["关联学期"] == settings.previous_semester
        assert handover["原认领教师"] == "方明"
        assert handover["接任教师"] == "周敏"
        assert handover["status"] == "待交接"
        assert store.find("improve_task", 301)["来源交接单"] == f"handover:{handover['id']}"

    def test_current_semester_task_cannot_handover(self):
        with pytest.raises(ValueError, match="只受理上一学期"):
            self.svc.create_entry({"来源任务": "304", "接任教师": "周敏"})

    def test_closed_task_cannot_handover(self):
        make_task(305, semester=settings.previous_semester, course="大学英语",
                  status="已验收", owner="赵敏", meeting_id=203)
        with pytest.raises(ValueError, match="已结案"):
            self.svc.create_entry({"来源任务": "305", "接任教师": "周敏"})

    def test_duplicate_handover_conflicts_single_handler(self):
        handover, _ = self.svc.create_entry({"来源任务": "301", "接任教师": "周敏"})
        with pytest.raises(ValueError, match="交接冲突"):
            self.svc.create_entry({"来源任务": "301", "接任教师": "李雷"})
        # 交接冻结：来源任务常规动作被拦截
        entry, message = self.task_svc.run_action(301, "申请验收")
        assert entry is None and "交接" in message

    def test_successor_same_as_owner_rejected(self):
        with pytest.raises(ValueError, match="接任教师与原认领教师相同"):
            self.svc.create_entry({"来源任务": "301", "接任教师": "方明"})

    def test_missing_required_fields(self):
        entry, missing = self.svc.create_entry({"来源任务": "301"})
        assert entry is None and "接任教师" in missing

    def test_eligibility_flips_during_and_after_handover(self):
        handover, _ = self.svc.create_entry({"来源任务": "301", "接任教师": "周敏"})
        view = self.svc.search_carried(meeting_id=201)[0][0]
        assert view["原人可提交材料"] is True
        assert view["接任人可继续执行"] is False
        assert view["交接单"] == handover["id"]

        # 未交材料不能完成
        assert self.svc.run_action(handover["id"], "完成交接")[0] is None
        # 空材料拒绝
        assert self.svc.run_action(handover["id"], "提交交接材料", "   ")[0] is None

        self.svc.run_action(handover["id"], "提交交接材料", "评分细则初稿与试评数据")
        assert handover["status"] == "交接中"

        done, message = self.svc.run_action(handover["id"], "完成交接")
        assert done["status"] == "已完成"
        assert "接续待办" in message

        # 来源任务结案并退出交接检索
        assert store.find("improve_task", 301)["status"] == "已交接"
        assert self.svc.search_carried(meeting_id=201)[1] == 0

        # 接续任务属于本学期，回链原会期，接任教师可领用
        new_id = int(done["接续任务"].split(":")[1])
        continuation = store.find("improve_task", new_id)
        assert continuation["关联学期"] == settings.current_semester
        assert continuation["来源纪要"] == "meeting:201"
        assert continuation["来源交接单"] == f"handover:{handover['id']}"
        assert continuation["原认领教师"] == "方明"  # 保留原人供回查
        claimed, _ = self.task_svc.run_action(new_id, "认领任务")
        assert claimed["status"] == "执行中" and claimed["执行人员"] == "周敏"

    def test_cancel_releases_freeze(self):
        handover, _ = self.svc.create_entry({"来源任务": "301", "接任教师": "周敏"})
        cancelled, _ = self.svc.run_action(handover["id"], "取消交接")
        assert cancelled["status"] == "已取消"
        source = store.find("improve_task", 301)
        assert source["来源交接单"] == ""
        # 解除冻结后重新出现在交接检索
        assert self.svc.search_carried(meeting_id=201)[1] == 1

    def test_legacy_task_cannot_be_directly_claimed_by_other_teacher(self):
        # 未发起交接时，旁人不能绕过交接直接抢领上学期有主遗留任务
        make_task(306, semester=settings.previous_semester, course="线性代数",
                  status="待认领", owner="", meeting_id=None)
        store.find("improve_task", 306)["原认领教师"] = "方明"
        entry, message = self.task_svc.run_action(306, "认领任务")
        assert entry is None and "跨学期交接" in message

    def test_original_meeting_keeps_historical_owner_after_handover(self):
        handover, _ = self.svc.create_entry({"来源任务": "301", "接任教师": "周敏"})
        self.svc.run_action(handover["id"], "提交交接材料", "阶段材料")
        self.svc.run_action(handover["id"], "完成交接")
        meeting = store.find("review_meeting", 201)
        assert meeting["原认领教师"] == "方明"
        assert meeting["status"] == "已分发"


class TestUnclaimedLegacyTask:
    def setup_method(self):
        clear_relevant()
        self.svc = HandoverService()
        make_meeting(202, "高等数学", "")
        make_task(302, semester=settings.previous_semester, course="高等数学",
                  status="待认领", owner="", meeting_id=202)

    def test_handover_without_original_owner_allowed(self):
        handover, missing = self.svc.create_entry({"来源任务": "302", "接任教师": "韩梅"})
        assert missing == [] and handover["原认领教师"] == ""
        view = self.svc.search_carried(meeting_id=202)[0][0]
        assert view["原人可提交材料"] is False
        assert "无人认领" in view["办理资格提示"]

        # 无原人则没有材料环节：提交材料被拒，可直接完成交接
        assert self.svc.run_action(handover["id"], "提交交接材料", "材料")[0] is None
        done, _ = self.svc.run_action(handover["id"], "完成交接")
        assert done["status"] == "已完成"
        new_id = int(done["接续任务"].split(":")[1])
        continuation = store.find("improve_task", new_id)
        assert continuation["关联学期"] == settings.current_semester
        assert continuation["执行人员"] == "韩梅"
        assert store.find("improve_task", 302)["status"] == "已交接"

    def test_meeting_distribution_carries_semester_fields(self):
        # 新建纪要分发后自动生成的任务应继承会期/课程/原认领教师
        clear_relevant()
        meeting_svc = ReviewMeetingService()
        meeting, _ = meeting_svc.create_entry({
            "会议主题": "专题复盘",
            "参会人员": "全体教师",
            "召开日期": "2026-06-30",
            "决议事项": "形成专项整改任务",
            "关联学期": settings.previous_semester,
            "关联课程": "线性代数",
            "原认领教师": "钱老师",
        })
        meeting_svc.run_action(meeting["id"], "签认纪要")
        meeting_svc.run_action(meeting["id"], "分发给教师")
        tasks = [t for t in store.rows("improve_task") if f"meeting:{meeting['id']}" in t["任务描述"]]
        assert len(tasks) == 1
        task = tasks[0]
        assert task["关联学期"] == settings.previous_semester
        assert task["关联课程"] == "线性代数"
        assert task["原认领教师"] == "钱老师"
        assert task["来源纪要"] == f"meeting:{meeting['id']}"
