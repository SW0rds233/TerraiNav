"""Optimistic, append-only edits. A retry must describe the same edit at the same visit."""
from datetime import date, datetime, timezone

from models import ExecutionEvent, FieldAssignment, FieldEvent, FieldIssue, InspectionRun
from .read import OPEN
from .dispatch import ensure_free


class Changed(Exception):
    pass


def parse(body, *, legacy=False):
    if not isinstance(body, dict):
        raise ValueError("请填写现场结果")
    revision, status, note, day = (body.get(k) for k in ("revision", "status", "note", "reviewDate"))
    verdict = body.get("verdict", "未核实" if legacy else None)
    if (type(revision) is not int or revision < 0 or not isinstance(note, str) or len(note) > 2000
            or status not in ("已完成", "发现异常", "需复查", "无法核实", "已解决")
            or verdict not in ("符合", "不符", "未核实", "无判读")
            or not isinstance(day, str) or (status == "需复查" and not day)
            or (status == "已解决" and day)):
        raise ValueError("请核对处置、判读反馈、备注及复查日期")
    if legacy and status not in ("已完成", "发现异常", "需复查"):
        raise ValueError("请打开逐项核验处理此状态")
    if not legacy and status != "已完成" and not note.strip():
        raise ValueError("请记录现场情况或未能核实的原因")
    try:
        review = date.fromisoformat(day) if day else None
        if review and review.isoformat() != day:
            raise ValueError
    except ValueError:
        raise ValueError("请填写有效的复查日期") from None
    return revision, dict(status=status, verdict=verdict, note=note, review_date=review)


def save_check(db, owner, run, number, body, *, legacy=False):
    # Serialize with skip and cancel on databases supporting row locks.
    db.query(InspectionRun.id).filter_by(id=run, user_id=owner).with_for_update().one()
    row = (db.query(FieldIssue, FieldAssignment.point)
           .join(FieldAssignment, FieldAssignment.issue_id == FieldIssue.id)
           .filter(FieldIssue.id == number, FieldIssue.user_id == owner, FieldAssignment.run_id == run)
           .with_for_update().one_or_none())
    if row is None:
        raise LookupError("本任务没有这项核验")
    issue, point = row
    ensure_free(db, owner, [number], run, lock=True)
    blocked = (db.query(ExecutionEvent).filter_by(run_id=run)
               .filter((ExecutionEvent.action == "cancel") |
                       ((ExecutionEvent.action == "skip") & (ExecutionEvent.point == point))).first())
    if blocked and not (blocked.action == "cancel" and issue.origin_run == run and
                        db.query(FieldEvent).filter_by(run_id=run, issue_id=number).first()):
        raise ValueError("该任务已取消或该站已跳过，请从今日队列重新安排")
    expected, fields = parse(body, legacy=legacy)
    if issue.revision != expected:
        previous = db.get(FieldEvent, (issue.id, issue.revision))
        if (issue.revision == expected+1 and previous and previous.run_id == run
                and all(getattr(issue, k) == v for k, v in fields.items())):
            return point
        raise Changed
    if legacy and (issue.origin_run != run or issue.verdict != "未核实" or issue.status in ("已解决", "无法核实")):
        raise ValueError("该事项已有现场核验记录，请从逐项核验更新")
    if fields["status"] == "已解决" and not issue.anomaly:
        raise ValueError("此项没有异常记录，请按现场结果核验")
    if issue.anomaly and issue.status in OPEN and fields["status"] == "已完成":
        raise ValueError("请用「已解决」明确关闭异常并填写处理依据")
    now = datetime.now(timezone.utc)
    update = dict(**fields, updated_at=now, revision=expected+1,
                  anomaly=1 if issue.anomaly or fields["status"] == "发现异常" else 0)
    changed = (db.query(FieldIssue).filter_by(id=issue.id, user_id=owner, revision=expected)
               .update(update, synchronize_session=False))
    if changed != 1:
        raise Changed
    db.add(FieldEvent(issue_id=number, revision=expected+1, run_id=run, point=point, recorded_at=now, **fields))
    db.flush()
    db.expire(issue)
    return point
