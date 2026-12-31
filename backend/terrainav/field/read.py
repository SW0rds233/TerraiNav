"""Read models shared by the workspace, the due queue, the evidence inspector and exports."""
from collections import defaultdict
from datetime import datetime
import json

from sqlalchemy import and_, exists

from models import (ExecutionEvent, FieldAssignment, FieldEvent, FieldIssue, InspectionResult, InspectionRun,
                    RunFacility, RunTemporaryPoint)
from .followups import CHINA
from .dispatch import annotate

OPEN = {"待核验", "发现异常", "需复查", "无法核实"}


def when(value):
    return value.isoformat() if value else ""


def state(i):
    return dict(status=i.status, note=i.note, verdict=i.verdict, reviewDate=when(i.review_date), revision=i.revision)


def describe(i, task):
    return dict(id=i.id, originRun=i.origin_run, originPoint=i.origin_point, task=task, name=i.point_name,
                label=i.label, facility=i.facility_id, cell=i.cell, anomaly=f"A-{i.id}" if i.anomaly else None,
                evidence=json.loads(i.evidence) if i.evidence else None, updated=i.updated_at.isoformat()+"Z",
                active=i.status in OPEN or bool(i.review_date), **state(i))


def base(db, owner):
    return (db.query(FieldIssue, InspectionRun.name)
            .join(InspectionRun, InspectionRun.id == FieldIssue.origin_run)
            .filter(FieldIssue.user_id == owner, InspectionRun.user_id == owner))


def events(db, owner, items):
    if not items:
        return items
    mapping = {i["id"]: i for i in items}
    for i in items:
        i["events"] = []
    rows = (db.query(FieldEvent, InspectionRun.name)
            .join(InspectionRun, InspectionRun.id == FieldEvent.run_id)
            .filter(InspectionRun.user_id == owner, FieldEvent.issue_id.in_(mapping))
            .order_by(FieldEvent.issue_id, FieldEvent.revision))
    for e, name in rows:
        mapping[e.issue_id]["events"].append(dict(**state(e), run=e.run_id, task=name, point=e.point,
                                                  recorded=e.recorded_at.isoformat()+"Z" if e.recorded_at else None))
    return annotate(db, owner, items)


def for_run(db, owner, run, number=None):
    rows = (base(db, owner).join(FieldAssignment, FieldAssignment.issue_id == FieldIssue.id)
            .add_columns(FieldAssignment.point, FieldAssignment.base_revision)
            .filter(FieldAssignment.run_id == run).order_by(FieldIssue.id))
    if number is not None:
        rows = rows.filter(FieldIssue.id == number)
    return events(db, owner, [dict(**describe(i, task), point=point, baseRevision=rev)
                              for i, task, point, rev in rows])


def for_facility(db, owner, facility):
    rows = base(db, owner).filter(FieldIssue.facility_id == facility.id).order_by(
        FieldIssue.updated_at.desc(), FieldIssue.id.desc())
    items = events(db, owner, [describe(i, task) for i, task in rows])
    passed = max((dict(id=i["id"], **e) for i in items for e in i["events"]
                  if e["recorded"] and e["status"] in ("已完成", "已解决")), key=lambda e: e["recorded"], default=None)
    old = (db.query(RunFacility.run_id, InspectionRun.name).join(InspectionRun)
           .filter(InspectionRun.user_id == owner, RunFacility.facility_id == facility.id,
                   ~exists().where(FieldAssignment.run_id == RunFacility.run_id)))
    return dict(facility=facility.as_dict(), items=items, lastPassed=passed,
                legacy=[dict(run=run, task=task) for run, task in old])


def queue(db, owner):
    # Hide untouched placeholders on abandoned visits. Keep actual findings and all appointments.
    abandoned = exists().where(ExecutionEvent.run_id == FieldIssue.origin_run,
                               (ExecutionEvent.action == "cancel") |
                               ((ExecutionEvent.action == "skip") & (ExecutionEvent.point == FieldIssue.origin_point)))
    rows = (base(db, owner).filter((FieldIssue.review_date.isnot(None)) | FieldIssue.status.in_(OPEN))
            .filter(~abandoned | (FieldIssue.revision > 0) | FieldIssue.review_date.isnot(None))
            .order_by(FieldIssue.review_date.is_(None), FieldIssue.review_date, FieldIssue.id))
    return annotate(db, owner, [describe(i, name) for i, name in rows])


def old_scheduled(db, owner):
    rows = (db.query(InspectionRun.id, InspectionRun.name, InspectionResult.point_id,
                     InspectionResult.point_name, InspectionResult.review_date, RunFacility.cell,
                     RunTemporaryPoint.cell.label("temporary_cell"))
            .join(InspectionResult, InspectionResult.run_id == InspectionRun.id)
            .outerjoin(RunFacility, and_(RunFacility.run_id == InspectionResult.run_id,
                                        RunFacility.facility_id == InspectionResult.point_id))
            .outerjoin(RunTemporaryPoint, and_(RunTemporaryPoint.run_id == InspectionResult.run_id,
                                              RunTemporaryPoint.point_id == InspectionResult.point_id))
            .filter(InspectionRun.user_id == owner, InspectionResult.review_date.isnot(None),
                    ~exists().where(FieldAssignment.run_id == InspectionRun.id))
            .order_by(InspectionResult.review_date, InspectionRun.id, InspectionResult.point_id))
    return [dict(run=r.id, task=r.name, point=r.point_id, cell=r.cell or r.temporary_cell or r.point_id,
                 name=r.point_name, reviewDate=r.review_date.isoformat()) for r in rows]


def scheduled(db, owner):
    result = old_scheduled(db, owner)
    result.extend(dict(run=i["originRun"], task=i["task"], point=i["originPoint"], cell=i["cell"],
                       name=i["name"], reviewDate=i["reviewDate"], issue=i["id"])
                  for i in queue(db, owner) if i["reviewDate"])
    return sorted(result, key=lambda v: (v["reviewDate"], v["run"], v["point"]))


def point_results(db, owner, run):
    """Old clients receive a read-only point summary. Never use this to update every linked issue."""
    rows = (db.query(FieldAssignment.point, FieldIssue).join(FieldIssue, FieldIssue.id == FieldAssignment.issue_id)
            .filter(FieldIssue.user_id == owner, FieldAssignment.run_id == run).order_by(FieldIssue.id))
    grouped = defaultdict(list)
    for point, item in rows:
        grouped[point].append(item)
    if not grouped:
        return [r.as_dict() for r in db.query(InspectionResult).filter_by(run_id=run)]
    out = []
    for point, items in grouped.items():
        if not any(i.revision or i.review_date for i in items):
            continue
        active = [i for i in items if i.status in OPEN or i.review_date]
        day = min((i.review_date for i in items if i.review_date), default=None)
        if len(items) == 1:
            i = items[0]
            status, note, revision = i.status, i.note, i.revision
        else:
            status = f"待办 {len(active)}/{len(items)}" if active else "已完成"
            note, revision = "请逐项回填", max(i.revision for i in items)
        out.append(dict(point=point, status=status, note=note, reviewDate=when(day), revision=revision))
    return out


def summaries(db, owner):
    today = datetime.now(CHINA).date()
    stats = defaultdict(lambda: dict(points=set(), filled=0, items=0, due=0, anomalies=0))
    submitted = exists().where(FieldEvent.run_id == FieldAssignment.run_id,
                               FieldEvent.issue_id == FieldAssignment.issue_id)
    for run, point, status, filled, day, abnormal in (
            db.query(FieldAssignment.run_id, FieldAssignment.point, FieldIssue.status, submitted,
                     FieldIssue.review_date, FieldIssue.anomaly)
            .join(FieldIssue, FieldIssue.id == FieldAssignment.issue_id).filter(FieldIssue.user_id == owner)):
        entry = stats[run]
        entry["points"].add(point)
        entry["items"] += 1
        entry["filled"] += int(filled)
        entry["due"] += int(bool(day and day <= today))
        entry["anomalies"] += int(bool(abnormal and status in OPEN))
    return {run: dict(v, points=len(v["points"])) for run, v in stats.items()}
