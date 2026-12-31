"""Field routes share the inspection session and never take a user ID from the request."""
from functools import wraps

from flask import Response, jsonify, request
from sqlalchemy.exc import IntegrityError

from models import Facility, FieldAssignment, FieldIssue, InspectionRun
from . import read, timing, progress
from .execution import apply_step
from .checks import Changed, save_check
from .dispatch import DispatchConflict
from .records import index_old_run, owned_run, promote
from .report import report


def register(history, connect, account):
    def authorized(handler):
        @wraps(handler)
        def wrapper(**kwargs):
            with connect() as db:
                owner = account(db)
                if not owner:
                    return jsonify(error="请重新登录后查看现场核验"), 401
                run = kwargs.get("run")
                if run is not None:
                    kwargs["run"] = str(run)
                    if not db.query(InspectionRun.id).filter_by(id=str(run), user_id=owner).first():
                        return jsonify(error="找不到该任务"), 404
                try:
                    return handler(db, owner, **kwargs)
                except (KeyError, IndexError, TypeError, AttributeError, OverflowError):
                    return jsonify(error="核验资料不完整，请核对记录"), 400
                except LookupError as exc:
                    return jsonify(error=str(exc)), 404
                except DispatchConflict as exc:
                    return jsonify(error=str(exc)), 409
                except ValueError as exc:
                    return jsonify(error=str(exc)), 400
        return wrapper

    @history.route("/<uuid:run>/field", methods=["GET", "POST"])
    @authorized
    def field(db, owner, run):
        if request.method == "POST" and not db.query(FieldAssignment).filter_by(run_id=run).first():
            try:
                index_old_run(db, owner, run)
                db.commit()
            except IntegrityError:
                db.rollback()
                if not db.query(FieldAssignment).filter_by(run_id=run).first():
                    return jsonify(error="无法导入旧回填，请重试"), 409
        return jsonify(items=read.for_run(db, owner, run), **progress.snapshot(db, run))

    @history.put("/<uuid:run>/execution")
    @authorized
    def step(db, owner, run):
        _, record = owned_run(db, owner, run, lock=True)
        try:
            result = apply_step(db, owner, run, record, request.get_json())
            db.commit()
        except (Changed, IntegrityError):
            db.rollback()
            return jsonify(error="执行进度已更新，请核对最新步骤", current=progress.snapshot(db, run)), 409
        return jsonify(result)

    @history.put("/<uuid:run>/issues/<int:number>")
    @authorized
    def update_issue(db, owner, run, number):
        try:
            save_check(db, owner, run, number, request.get_json())
            db.commit()
        except (Changed, IntegrityError):
            db.rollback()
            current = next(iter(read.for_run(db, owner, run, number)), None)
            return jsonify(error="此项已有更新，请核对两个版本", current=current), 409
        return jsonify(read.for_run(db, owner, run, number)[0])

    @history.get("/field/queue")
    @authorized
    def field_queue(db, owner):
        return jsonify(items=read.queue(db, owner), legacy=read.old_scheduled(db, owner))

    @history.get("/field/evidence/<int:history_id>")
    @authorized
    def evidence_feedback(db, owner, history_id):
        rows = read.base(db, owner).filter(FieldIssue.history_id == history_id).order_by(FieldIssue.id)
        return jsonify(items=read.events(db, owner, [read.describe(i, name) for i, name in rows]))

    @history.get("/facilities/<int:facility_id>/archive")
    @authorized
    def facility_archive(db, owner, facility_id):
        f = db.query(Facility).filter_by(user_id=owner, id=facility_id).one_or_none()
        if not f:
            return jsonify(error="找不到该设施"), 404
        return jsonify(read.for_facility(db, owner, f))

    @history.post("/<uuid:run>/temporary/<int(signed=True):point>/promote")
    @authorized
    def promote_point(db, owner, run, point):
        try:
            result = promote(db, owner, run, point, request.get_json())
            db.commit()
        except IntegrityError:
            db.rollback()
            return jsonify(error="此点已更新，请重新核对设施档案"), 409
        return jsonify(result)

    @history.put("/<uuid:run>/timing")
    @authorized
    def save_timing(db, owner, run):
        _, record = owned_run(db, owner, run, lock=True)
        try:
            result = timing.save(db, run, record, request.get_json())
            db.commit()
        except (Changed, IntegrityError):
            db.rollback()
            return jsonify(error="实绩已有新版本，请对照后再提交", current=timing.latest(db, run)), 409
        return jsonify(result)

    @history.get("/<uuid:run>/report")
    @authorized
    def export_field_report(db, owner, run):
        row, record = owned_run(db, owner, run)
        items = read.for_run(db, owner, run)
        if not items:
            return jsonify(error="请先在工作台开启旧记录的逐项核验"), 409
        snapshot = progress.snapshot(db, run)
        content = report(row, record, items, snapshot["timing"], snapshot["execution"])
        return Response(content, mimetype="text/html", headers={
            "Content-Disposition": f'attachment; filename="TerraiNav-{run}.html"',
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        })
