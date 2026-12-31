"""Build execution views from append-only events without loading any map image."""
from sqlalchemy import and_, func
from models import ExecutionEvent, FieldDispatch, InspectionRun, InspectionTiming
from . import timing

STATES = {"manual": "completed", "return": "completed", "cancel": "cancelled", "pause": "paused"}


def history_states(db, owner):
    last = (db.query(ExecutionEvent.run_id, func.max(ExecutionEvent.revision).label("revision"))
            .join(InspectionRun).filter(InspectionRun.user_id == owner)
            .group_by(ExecutionEvent.run_id).subquery())
    rows = db.query(ExecutionEvent.run_id, ExecutionEvent.action).join(
        last, and_(ExecutionEvent.run_id == last.c.run_id, ExecutionEvent.revision == last.c.revision))
    result = {key: STATES.get(action, "running") for key, action in rows}
    for key, in (db.query(InspectionTiming.run_id).join(InspectionRun)
                 .filter(InspectionRun.user_id == owner).distinct()):
        result.setdefault(key, "completed")
    for key, in (db.query(FieldDispatch.run_id).join(InspectionRun)
                 .filter(InspectionRun.user_id == owner).distinct()):
        result.setdefault(key, "ready")
    return result


def events(db, run):
    return [dict(action=e.action, point=e.point, at=e.at, note=e.note)
            for e in db.query(ExecutionEvent).filter_by(run_id=run).order_by(ExecutionEvent.revision)]


def project(log, actual):
    state = STATES.get(log[-1]["action"], "running") if log else "completed" if actual else "ready"
    current = None
    finished, skipped = [], []
    for e in log:
        if e["action"] == "arrive":
            current = e["point"]
        elif e["action"] == "finish":
            finished.append(current)
            current = None
        elif e["action"] == "skip":
            skipped.append(e["point"])
    manual = bool(actual and actual.get("source") != "steps")
    if manual:
        finished = [v["point"] for v in actual["visits"]]
    return dict(revision=len(log), state=state, events=[] if manual else log, current=current,
                finished=finished, skipped=skipped, manual=manual)


def snapshot(db, run):
    actual = timing.latest(db, run)
    return dict(execution=project(events(db, run), actual), timing=actual)
