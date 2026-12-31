"""Opt-in, one-child-at-a-time execution with short transactions and replay protection."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy.exc import IntegrityError

from models import DetailStudy, EvidenceBranch
from terrainav.review.edits import text
from terrainav.review.repository import fingerprint
from terrainav.storage.reports import pack, unpack
from terrainav.storage.versions import RevisionConflict
from . import sampling
from .geometry import children


def lookup(db, branch, key):
    if not isinstance(key, str) or len(key) != 64:
        raise ValueError("无效的精查编号")
    row = db.get(DetailStudy, key, populate_existing=True)
    if row and row.branch_id != branch:
        raise LookupError("未找到精查")
    return row


def stale(row):
    return row.updated_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc)-timedelta(minutes=10)


def check_head(db, branch, revision):
    if db.get(EvidenceBranch, branch, populate_existing=True).head_revision != revision:
        raise RevisionConflict("复核版本已更新，旧精查不能覆盖本版")


def write(db, branch, revision, generation, state, raster=None):
    check_head(db, branch, revision)
    key = state["study"]["id"]
    values = dict(generation=generation+1, payload=pack(state))
    if generation:
        changed = db.query(DetailStudy).filter_by(id=key, branch_id=branch, generation=generation).update(
            values, synchronize_session=False)
        if not changed:
            raise RevisionConflict("精查进度已变化，请重新检查")
    else:
        try:
            db.add(DetailStudy(id=key, branch_id=branch, base_revision=revision, raster=raster, **values))
            db.flush()
        except IntegrityError:
            raise RevisionConflict("精查已在其他窗口启动，请重新检查") from None


def begin(session, branch, plan, parent, crop, state, payload, fetch_tile):
    request_id = text(payload.get("request_id"), "操作编号", 64)
    digest = fingerprint(payload)
    if state and state["request_id"] == request_id:
        if digest != state["submission"]:
            raise RevisionConflict("该操作编号已用于其他精查参数")
        return state["study"]
    if payload.get("plan_id") != plan["plan_id"]:
        raise RevisionConflict("发送范围、版本或剩余任务已变化，请重新检查")
    if plan["blocked"]:
        raise ValueError(plan["blocked"])
    if not plan["scheduled"] and state:
        return state["study"]
    raster = None
    if not state:
        raster = sampling.collect(plan, parent, crop, fetch_tile)
        study = {k: plan[k] for k in ("base_revision", "snapshot_id", "parent_id", "size", "profile", "source",
                                      "parent_window", "parent_size", "parent_digest", "captured_at", "imagery_date",
                                      "mode", "model", "zoom", "image_size", "prompt_version", "rule_version")}
        study.update(id=plan["study_id"], raster_digest=sha256(raster).hexdigest() if raster else None,
                     children=children(parent, plan["size"], *plan["image_size"]), calls=0)
    else:
        study = state["study"]
    study.update(status="running", queue=plan["scheduled"], reason=plan["reason"])
    state = dict(study=study, request_id=request_id, submission=digest, model_key=plan["model_key"],
                 completed=[], pending=None)
    with session() as db, db.begin():
        write(db, branch, plan["base_revision"], plan["generation"], state, raster)
    return study


def needs_retry(child):
    return "facts" not in child or any(f["status"] == "failed" for f in child["facts"])


def needs_image(child, profile):
    return profile != "relief" and ("facts" not in child or any(f["status"] == "failed" for f in child["facts"][:3]))


def _finish(study):
    if study["queue"]:
        return
    cells = study["children"]
    if any("facts" not in c for c in cells):
        study["status"] = "paused"
    elif any(any(f["required"] and f["status"] == "failed" for f in c["facts"]) for c in cells):
        study["status"] = "partial"
    elif not any(c["score"] is not None for c in cells):
        study["status"] = "unresolved"
    else:
        study["status"] = "complete"


def advance(session, branch, payload, model, model_key, fetch_dem, pause=False):
    key = payload.get("study_id")
    child_id = payload.get("child_id")
    revision = payload["base_revision"]
    with session() as db, db.begin():
        row = lookup(db, branch, key)
        if not row or row.base_revision != revision:
            raise RevisionConflict("精查与当前版本不符")
        state = unpack(row.payload)
        study = state["study"]
        if payload.get("request_id") != state["request_id"]:
            raise RevisionConflict("该批操作已被替换")
        if pause:
            if study["status"] == "running":
                study.update(status="paused", queue=[])
                write(db, branch, revision, row.generation, state)
            return study
        if type(child_id) is not int:
            raise ValueError("请选择子格")
        if child_id in state["completed"]:
            return study
        if (study["status"] != "running" or study["queue"][:1] != [child_id] or state["pending"]
                or model_key != state["model_key"]):
            raise RevisionConflict("子格不在当前批次、已暂停或模型已变化")
        child = study["children"][child_id-1]
        raster = row.raster
        state["pending"] = child_id
        write(db, branch, revision, row.generation, state)

    # Neither SQL locks nor an open transaction cross a model/DEM call.
    result = sampling.analyze(child, study, raster, model, fetch_dem)
    with session() as db, db.begin():
        row = lookup(db, branch, key)
        state = unpack(row.payload)
        study = state["study"]
        if state["request_id"] != payload["request_id"] or state["pending"] != child_id:
            raise RevisionConflict("子格结果已过期，未写入当前批次")
        if needs_image(child, study["profile"]):
            study["calls"] += 1
        study["children"][child_id-1] = result
        state["completed"].append(child_id)
        state["pending"] = None
        if study["status"] == "running":
            study["queue"].pop(0)
            _finish(study)
        write(db, branch, revision, row.generation, state)
    return study
