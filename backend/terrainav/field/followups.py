"""Only explicit dated follow-ups enter the today's-visit draft."""
from datetime import datetime, timedelta, timezone

from models import FieldIssue, InspectionRun
from .dispatch import ensure_free

CHINA = timezone(timedelta(hours=8))


class StaleQueue(ValueError):
    pass


def resolve_followups(db, owner, record, freeze, run_id=None):
    if "followups" in record:
        raise ValueError("复查来源由服务器读取")
    refs = record.get("fieldRefs")
    if refs is None and "fieldRefs" not in record:
        return []
    if not isinstance(refs, list) or not refs or "handoff" in record:
        raise ValueError("请从今日队列选择复查事项")
    ids = set()
    for ref in refs:
        if (not isinstance(ref, dict) or set(ref) != {"id", "point", "revision"}
                or any(type(ref[k]) is not int or not 0 <= ref[k] <= 2147483647 for k in ref)
                or not ref["id"] or not ref["point"] or ref["id"] in ids
                or ref["point"] not in record["planning"]["required"] or ref["point"] not in record["due"]):
            raise ValueError("复查编号不可重复，合并后的到期设施须保留必查")
        ids.add(ref["id"])
    query = (db.query(FieldIssue, InspectionRun.name)
             .join(InspectionRun, FieldIssue.origin_run == InspectionRun.id)
             .filter(FieldIssue.user_id == owner, FieldIssue.id.in_(ids)))
    if freeze:
        query = query.order_by(FieldIssue.id).with_for_update()
    rows = {i.id: (i, name) for i, name in query}
    today = datetime.now(CHINA).date()
    snapshots = []
    for ref in refs:
        if ref["id"] not in rows:
            raise LookupError("找不到复查事项")
        item, task = rows[ref["id"]]
        if ref["point"] != item.facility_id:
            raise ValueError("所选事项与设施不匹配")
        if item.revision != ref["revision"] or not item.review_date or item.review_date > today:
            raise StaleQueue("预约或核查状态已变化，请刷新今日队列后再编排")
        snapshots.append(dict(**ref, task=task, originRun=item.origin_run, originPoint=item.origin_point,
                              label=item.label, reviewDate=item.review_date.isoformat(),
                              anomaly=f"A-{item.id}" if item.anomaly else None, status=item.status))
    ensure_free(db, owner, ids, run_id, lock=freeze)
    if freeze:
        record["followups"] = snapshots
    return snapshots
