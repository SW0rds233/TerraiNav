"""Dispatch locks exist only for dated follow-ups, never for a facility as a whole."""
from models import FieldAssignment, FieldDispatch, FieldEvent, FieldIssue, InspectionRun


class DispatchConflict(ValueError):
    pass


def conflicts(db, owner, numbers, current_run=None, *, lock=False):
    if not numbers:
        return {}
    query = (db.query(FieldDispatch.issue_id, InspectionRun.id, InspectionRun.name, FieldAssignment.point)
             .join(InspectionRun, InspectionRun.id == FieldDispatch.run_id)
             .join(FieldAssignment, (FieldAssignment.issue_id == FieldDispatch.issue_id) &
                   (FieldAssignment.run_id == FieldDispatch.run_id))
             .filter(InspectionRun.user_id == owner, FieldDispatch.issue_id.in_(numbers)))
    if current_run:
        query = query.filter(FieldDispatch.run_id != current_run)
    if lock:
        query = query.with_for_update()
    return {i: dict(run=run, task=name, point=point) for i, run, name, point in query}


def annotate(db, owner, records):
    assigned = conflicts(db, owner, [i["id"] for i in records])
    for i in records:
        if i["id"] in assigned:
            i["dispatch"] = assigned[i["id"]]
    return records


def ensure_free(db, owner, ids, current_run=None, *, lock=False):
    used = conflicts(db, owner, ids, current_run, lock=lock)
    if used:
        number = min(used)
        raise DispatchConflict(f"事项 #{number} 已安排在「{used[number]['task']}」，请从今日队列打开该任务。")


def reserve(db, run, refs):
    db.add_all(FieldDispatch(run_id=run, issue_id=ref["id"]) for ref in refs)


def release(db, run):
    db.query(FieldDispatch).filter_by(run_id=run).delete(synchronize_session=False)


def claim_existing(db, owner, run, refs):
    """Acquire unclaimed F-era follow-ups only on explicit start. Never rewrite the snapshot."""
    if not refs:
        return
    ids = [ref["id"] for ref in refs]
    held = {i for i, in db.query(FieldDispatch.issue_id).filter_by(run_id=run)}
    missing = [ref for ref in refs if ref["id"] not in held]
    if not missing:
        return
    current = dict(db.query(FieldIssue.id, FieldIssue.revision)
                   .filter(FieldIssue.user_id == owner, FieldIssue.id.in_(ids))
                   .order_by(FieldIssue.id).with_for_update().all())
    ensure_free(db, owner, ids, run, lock=True)
    for ref in missing:
        revision = current.get(ref["id"])
        if revision != ref["revision"]:
            event = db.get(FieldEvent, (ref["id"], revision)) if revision else None
            if not event or event.run_id != run:
                raise DispatchConflict("原复查事项已有新处置，请从今日队列核对后重新编排")
    reserve(db, run, missing)
