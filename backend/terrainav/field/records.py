"""Create field items only from the frozen, account-checked snapshot and its selected visits."""
from datetime import date
import gzip
import json
from uuid import NAMESPACE_URL, uuid5

from models import Facility, FieldAssignment, FieldEvent, FieldIssue, InspectionResult, InspectionRun
from terrainav.handoff.catalog import containing


def owned_run(db, owner, run, *, lock=False):
    query = db.query(InspectionRun).filter_by(id=run, user_id=owner)
    row = (query.with_for_update() if lock else query).one_or_none()
    if not row:
        raise LookupError("找不到该任务")
    return row, json.loads(gzip.decompress(row.payload))


def visits(record):
    return record["plan"]["selected"]["visits"] if record["version"] == 3 else record["points"]


def positions(record):
    cells = record["snapshot"]["cells"]
    if record["version"] == 1:
        return {i: cells[i-1]["center"] for i in record["points"]}
    return {p["id"]: [p["lat"], p["lng"]] for p in [*record["facilities"], *record.get("temporary", [])]}


def source_items(record, point):
    key = next((p["issue"] for p in record.get("temporary", []) if p["id"] == point), None)
    for item in record.get("handoff", {}).get("items", []):
        if point in item["ids"] or item["key"] == key:
            yield item


def create_links(db, row, record, cells=None, old_results=()):
    """Atomic with a new run. An old aggregate is never broadcast to independent source items."""
    coords = positions(record)
    old = {r.point_id: r for r in old_results}
    brief = record.get("handoff", {})
    names = {f["id"]: f["name"] for f in record.get("facilities", [])}
    linked = {r["point"] for r in record.get("fieldRefs", [])}
    for ref in record.get("fieldRefs", []):
        db.add(FieldAssignment(run_id=row.id, issue_id=ref["id"], point=ref["point"],
                               base_revision=ref["revision"]))
    for point in visits(record):
        if point in linked:
            continue
        info = record.get("pointInfo", {}).get(str(point), {})
        previous = old.get(point)
        label = (info.get("name") or (previous and previous.point_name) or names.get(point)
                 or (f"临时点 T-{-point}" if point < 0 else f"格 {point}"))
        cell = (cells or {}).get(point)
        if not cell:
            found = containing(record["snapshot"]["cells"], *coords[point])
            cell = point if record["version"] == 1 else found["id"]
        sources = list(source_items(record, point)) or [None]
        if previous and len(sources) > 1:
            sources.append(None)
        for item in sources:
            legacy = previous if len(sources) == 1 or item is None else None
            evidence = dict(source=brief["source"], item=item) if item else None
            description = (item["reason"] if item else
                           "原点位汇总回填" if len(sources) > 1 else info.get("items") or "现场检查")
            issue = FieldIssue(
                user_id=row.user_id, origin_run=row.id, origin_point=point, cell=cell, point_name=label,
                facility_id=point if point > 0 and record["version"] >= 2 else None,
                source_key=item["key"] if item else "point", label=description,
                history_id=evidence["source"]["history_id"] if evidence else None,
                evidence=json.dumps(evidence, ensure_ascii=False) if evidence else None,
                review_date=date.fromisoformat(item["due"]) if item and item.get("due") else None)
            if legacy:
                issue.status, issue.note, issue.review_date = legacy.status, legacy.note, legacy.review_date
                issue.revision, issue.anomaly = legacy.revision, int(legacy.status == "发现异常")
            db.add(issue)
            db.flush()
            db.add(FieldAssignment(run_id=row.id, issue_id=issue.id, point=point, base_revision=0))
            if legacy:
                db.add(FieldEvent(issue_id=issue.id, revision=legacy.revision, run_id=row.id, point=point,
                                  status=legacy.status, note=legacy.note, verdict="未核实",
                                  review_date=legacy.review_date))


def index_old_run(db, owner, run):
    row, record = owned_run(db, owner, run)
    prior = db.query(InspectionResult).filter_by(run_id=run).all()
    create_links(db, row, record, old_results=prior)


def promote(db, owner, run, point, body):
    _, record = owned_run(db, owner, run)
    if point >= 0 or record["version"] != 3 or point not in visits(record):
        raise ValueError("请选择实际纳入路线的临时点")
    if not isinstance(body, dict) or not isinstance(body.get("name"), str) or not isinstance(body.get("items"), str):
        raise ValueError("请填写设施名称与检查事项")
    name, items = body["name"].strip(), body["items"]
    if not 1 <= len(name) <= 60 or len(items) > 2000:
        raise ValueError("请填写 1 至 60 字的名称和不超过 2000 字的事项")
    lat, lng = positions(record)[point]
    req = str(uuid5(NAMESPACE_URL, f"terrainav:facility:{owner}:{run}:{point}"))
    q = db.query(FieldIssue).filter_by(user_id=owner, origin_run=run, origin_point=point)
    if not q.count():
        raise ValueError("请先启用任务的逐项核验")
    f = db.query(Facility).filter_by(user_id=owner, request_id=req).one_or_none()
    if not f:
        f = Facility(user_id=owner, request_id=req, name=name, items=items, lat=lat, lng=lng)
        db.add(f)
        db.flush()
    if (f.lat, f.lng, f.name, f.items) != (lat, lng, name, items):
        raise ValueError("该临时点已经登记，请核对原设施")
    q.filter(FieldIssue.facility_id.is_(None)).update({"facility_id": f.id}, synchronize_session=False)
    return f.as_dict()
