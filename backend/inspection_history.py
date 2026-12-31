"""Immutable, account-owned inspection records. Lists never load snapshot images."""

import gzip
import hashlib
import json
import math
import secrets
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from flask import Blueprint, Response, jsonify, request
from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError

from database import get_db
from terrainav.handoff.records import attach as attach_handoff
from terrainav.planning.records import calculate
from models import Facility, InspectionRun, LoginSession, InspectionResult, RunFacility, RunTemporaryPoint

history = Blueprint("inspection_history", __name__, url_prefix="/api/inspection_runs")


def issue_session(user_id):
    token = secrets.token_hex(32)
    now = datetime.now(timezone.utc)
    with get_db() as db, db.begin():
        db.query(LoginSession).filter(LoginSession.expires <= now).delete(synchronize_session=False)
        db.add(LoginSession(digest=hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
                            expires=now + timedelta(days=30)))
    return token


def account(db):
    auth = request.authorization
    if not auth or auth.type.lower() != "bearer" or not auth.token:
        return None
    return db.query(LoginSession.user_id).filter(
        LoginSession.digest == hashlib.sha256(auth.token.encode()).hexdigest(),
        LoginSession.expires > datetime.now(timezone.utc)).scalar()


@history.route("/facilities", methods=["GET", "POST"])
def facilities():
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录以访问设施库"), 401
        owned = db.query(Facility).filter_by(user_id=owner)
        if request.method == "GET":
            return jsonify([f.as_dict() for f in owned.order_by(Facility.id)])
        body = request.get_json()
        try:
            request_id = str(UUID(body["requestId"]))
            name, items = body["name"].strip(), body["items"]
            lat, lng = body["lat"], body["lng"]
            if (not 1 <= len(name) <= 60 or not isinstance(items, str) or len(items) > 2000
                    or type(lat) not in (int, float) or type(lng) not in (int, float)
                    or not -85.051129 <= lat <= 85.051129 or not -180 <= lng <= 180):
                raise ValueError
        except (TypeError, ValueError, AttributeError, KeyError):
            return jsonify(error="请填写设施名称、有效经纬度和检查事项（可留空）"), 400
        facility = Facility(user_id=owner, request_id=request_id, name=name, items=items, lat=lat, lng=lng)
        db.add(facility)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            facility = owned.filter_by(request_id=request_id).one_or_none()
            if not facility or (facility.name, facility.items, facility.lat, facility.lng) != (name, items, lat, lng):
                return jsonify(error="该登记请求已用于其他内容，请重新登记"), 409
        return jsonify(facility.as_dict())


def validate(record):
    if type(record["version"]) is not int or record["version"] not in (1, 2, 3):
        raise ValueError("无法读取此任务版本")
    if record["version"] < 3 and any(k in record for k in ("plan", "planKey", "planning", "temporary")):
        raise ValueError("临时点与冻结方案需要 v3 任务")
    if record.get("reviewOrder", "entered") not in ("entered", "nearest"):
        raise ValueError("未知复查策略")
    snap = record["snapshot"]
    rows, cols = snap["rows"], snap["cols"]
    cells = snap["cells"]
    if not (type(rows) is int and type(cols) is int and 1 <= rows <= 24 and 1 <= cols <= 24
            and len(cells) == rows * cols and snap["image"].startswith("data:image/png;base64,")):
        raise ValueError("地图快照不完整")
    bounds = snap["bounds"]
    if not (-86 <= bounds["south"] < bounds["north"] <= 86 and -180 <= bounds["west"] < bounds["east"] <= 180):
        raise ValueError("地图范围无效")
    for i, cell in enumerate(cells, 1):
        if cell["id"] != i or any(len(cell[k]) != 2 or not all(map(math.isfinite, cell[k]))
                                 for k in ("nw", "se", "center")):
            raise ValueError("格子坐标或编号无效")
    points, due = record["points"], record["due"]
    if not points or not isinstance(points, list) or not isinstance(due, list):
        raise ValueError("请至少选择一个检查点")
    if (type(record["start"]) is not int or record["start"] <= 0
            or any(type(i) is not int or not i or (i < 0 and record["version"] < 3) for i in [*points, *due])):
        raise ValueError("点位编号无效")
    for i in ([record["start"], *points] if record["version"] == 1 else [record["start"]]):
        if i > len(cells) or cells[i-1]["missing"]:
            raise ValueError("所选格子不可用")
    if len(set(points)) != len(points) or not set(due).issubset(points):
        raise ValueError("检查点顺序或到期点无效")
    details = record.get("pointInfo", {})
    if not isinstance(details, dict) or not details.keys() <= {str(point) for point in points}:
        raise ValueError("检查事项必须对应任务中的检查点")
    for info in details.values():
        if (not isinstance(info, dict) or not isinstance(info.get("name"), str)
                or len(info["name"]) > 60 or not isinstance(info.get("items"), str)
                or len(info["items"]) > 2000):
            raise ValueError("检查点名称或事项无效")
    if not all(math.isfinite(record[k]) and record[k] > 0 for k in ("speed", "budget")):
        raise ValueError("速度和时限须为正数")


def saved_facility_cells(db, owner, record):
    if record["version"] == 1:
        return {}
    supplied = record["facilities"]
    points = set(record["points"])
    if (not isinstance(supplied, list) or len(supplied) != len(points)
            or {f["id"] for f in supplied} != points):
        raise ValueError("设施清单与任务点不一致")
    registry = {f.id: f.as_dict() for f in db.query(Facility).filter(
        Facility.user_id == owner, Facility.id.in_(points))}
    occupied = {}
    cells = record["snapshot"]["cells"]
    for f in supplied:
        if registry.get(f["id"]) != f:
            raise ValueError("设施未登记或设施信息不一致")
        cell = next((c for c in cells if c["se"][0] <= f["lat"] <= c["nw"][0]
                     and c["nw"][1] <= f["lng"] <= c["se"][1]), None)
        if cell is None or cell["missing"]:
            raise ValueError("设施位置不在有效网格内")
        occupied[f["id"]] = cell["id"]
    return occupied


@history.post("/plan")
def preview_plan():
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录以试算巡查方案"), 401
        try:
            answer, _ = calculate(db, owner, request.get_json())
        except (KeyError, IndexError, TypeError, AttributeError, OverflowError):
            return jsonify(error="请检查巡查参数、网格和点位"), 400
        except LookupError:
            return jsonify(error="找不到这份选点清单"), 404
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(answer)


@history.route("", methods=["GET", "POST"])
def collection():
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录以访问双任务历史"), 401
        if request.method == "GET":
            rows = db.query(InspectionRun.id, InspectionRun.name, InspectionRun.created_at).filter_by(
                user_id=owner).order_by(InspectionRun.created_at.desc(), InspectionRun.id).all()
            return jsonify([dict(id=r.id, name=r.name, created=r.created_at.isoformat() + "Z") for r in rows])
        body = request.get_json()
        try:
            run_id = str(UUID(body["id"]))
            name = body["name"].strip()
            if not 1 <= len(name) <= 200:
                raise ValueError("任务名须为 1 至 200 个字符")
            record = body["record"]
            validate(record)
            try:
                if record["version"] == 3:
                    plan, occupied = calculate(db, owner, record, freeze=True)
                    if not plan["selected"]:
                        return jsonify(error="当前方案未满足约束或没有可到访的检查点，无法冻结"), 400
                    if record.pop("planKey", None) != plan["key"]:
                        return jsonify(error="试算结果与当前输入不一致，请重新试算后冻结"), 409
                    record["plan"] = plan
                else:
                    occupied = saved_facility_cells(db, owner, record)
                    if "handoff" in record:
                        attach_handoff(db, owner, record)
            except (KeyError, IndexError):
                raise
            except LookupError:
                return jsonify(error="找不到这份选点清单"), 404
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
            packed = gzip.compress(json.dumps(record, separators=(",", ":"), sort_keys=True,
                                              allow_nan=False).encode(), compresslevel=1, mtime=0)
        except (IndexError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return jsonify(error="任务名称、点位或地图数据无效"), 400
        db.add(InspectionRun(id=run_id, user_id=owner, name=name, payload=packed))
        try:
            db.flush()
            db.add_all(RunFacility(run_id=run_id, facility_id=facility_id, cell=cell)
                       for facility_id, cell in occupied.items() if facility_id > 0)
            db.add_all(RunTemporaryPoint(run_id=run_id, point_id=i, cell=cell)
                       for i, cell in occupied.items() if i < 0)
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.get(InspectionRun, run_id)
            if not existing or existing.user_id != owner or existing.name != name or existing.payload != packed:
                return jsonify(error="保存内容已变化，请再次保存为新记录"), 409
        return jsonify(id=run_id)


@history.get("/<uuid:run_id>")
def detail(run_id):
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录以访问双任务历史"), 401
        row = db.query(InspectionRun.payload).filter_by(user_id=owner, id=str(run_id)).first()
        if not row:
            return jsonify(error="找不到这条任务记录"), 404
        return Response(gzip.decompress(row.payload), mimetype="application/json")


@history.get("/scheduled")
def scheduled():
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录"), 401
        rows = (db.query(InspectionRun.id, InspectionRun.name, InspectionResult.point_id,
                         InspectionResult.point_name, InspectionResult.review_date, RunFacility.cell,
                         RunTemporaryPoint.cell.label("temporary_cell"))
                .join(InspectionResult, InspectionResult.run_id == InspectionRun.id)
                .outerjoin(RunFacility, and_(RunFacility.run_id == InspectionResult.run_id,
                                            RunFacility.facility_id == InspectionResult.point_id))
                .outerjoin(RunTemporaryPoint, and_(RunTemporaryPoint.run_id == InspectionResult.run_id,
                                                  RunTemporaryPoint.point_id == InspectionResult.point_id))
                .filter(InspectionRun.user_id == owner, InspectionResult.review_date.isnot(None))
                .order_by(InspectionResult.review_date, InspectionRun.id, InspectionResult.point_id))
        return jsonify([dict(run=r.id, task=r.name, point=r.point_id, cell=r.cell or r.temporary_cell or r.point_id,
                             name=r.point_name,
                             reviewDate=r.review_date.isoformat()) for r in rows])


@history.get("/<uuid:run_id>/results")
def results(run_id):
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录"), 401
        run = db.query(InspectionRun.id).filter_by(id=str(run_id), user_id=owner).first()
        if not run:
            return jsonify(error="找不到这条任务记录"), 404
        return jsonify([r.as_dict() for r in db.query(InspectionResult).filter_by(run_id=str(run_id))])


@history.put("/<uuid:run_id>/results/<int(signed=True):point>")
def write_result(run_id, point):
    body = request.get_json()
    with get_db() as db:
        owner = account(db)
        if not owner:
            return jsonify(error="请重新登录"), 401
        run = db.query(InspectionRun).filter_by(id=str(run_id), user_id=owner).first()
        if not run:
            return jsonify(error="找不到这条任务记录"), 404
        record = json.loads(gzip.decompress(run.payload))
        if record["version"] == 3 and point not in record["plan"]["selected"]["visits"]:
            return jsonify(error="只能回填本次已冻结路线内的到访点"), 400
        if point not in record["points"]:
            return jsonify(error="该点不在任务检查点中"), 400
        try:
            status, note, day, revision = (body[k] for k in ("status", "note", "reviewDate", "revision"))
            if (status not in ("已完成", "发现异常", "需复查") or not isinstance(note, str)
                    or len(note) > 2000 or not isinstance(day, str) or type(revision) != int or revision < 0):
                raise ValueError
            review = date.fromisoformat(day) if day else None
            if (status == "需复查" and not review) or (review and review.isoformat() != day):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return jsonify(error="请检查结果、备注和复查日期；需复查的点必须填写日期"), 400
        fields = dict(status=status, note=note, review_date=review, revision=revision+1)
        key = (str(run_id), point)
        try:
            if revision == 0:
                name = record.get("pointInfo", {}).get(str(point), {}).get("name", "")
                if not name and point < 0:
                    name = f"临时点 T-{abs(point)}"
                if not name and record["version"] >= 2 and point > 0:
                    name = next(f["name"] for f in record["facilities"] if f["id"] == point)
                db.add(InspectionResult(run_id=key[0], point_id=point, point_name=name, **fields))
            else:
                changed = db.query(InspectionResult).filter_by(
                    run_id=key[0], point_id=point, revision=revision).update(fields)
                if not changed:
                    raise ValueError
            db.commit()
        except (IntegrityError, ValueError):
            db.rollback()
            current = db.get(InspectionResult, key)
            if not current or (current.status, current.note, current.review_date) != (status, note, review):
                return jsonify(error="该点已有更新，请重新打开任务核对后提交"), 409
        return jsonify(db.get(InspectionResult, key).as_dict())
