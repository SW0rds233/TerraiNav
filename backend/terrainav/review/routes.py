"""Account-bound HTTP contracts for terrain review copies."""
from flask import Blueprint, g, jsonify, request

from inspection_history import account
from terrainav.storage.versions import fork_report, read_revision, RevisionConflict
from terrainav.detail.routes import register as register_detail
from terrainav.handoff.routes import register as register_handoff
from .repository import list_branches, save_draft
from .rejudge import prepare, execute
from .service import apply, proposal, view


def _body(*allowed, base=True):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - set(allowed) - ({"base_revision"} if base else set()):
        raise ValueError("请检查复核请求的字段")
    if base and (type(data.get("base_revision")) is not int or data["base_revision"] < 1):
        raise ValueError("缺少有效的基准版本")
    return data


def review_routes(session, files, analyzer, fetch_tile, fetch_dem):
    bp = Blueprint("reviews", __name__, url_prefix="/api")

    @bp.errorhandler(LookupError)
    def not_found(_):
        return jsonify(success=False, error="复核记录不存在或无权访问"), 404

    @bp.errorhandler(RevisionConflict)
    def conflict(exc):
        return jsonify(success=False, error=str(exc)), 409

    @bp.errorhandler(ValueError)
    def invalid(exc):
        return jsonify(success=False, error=str(exc)), 400

    @bp.before_request
    def authenticate():
        # Browsers negotiate allowed headers without sending the account token.
        if request.method == "OPTIONS":
            return None
        with session() as db:
            g.reviewer = account(db)
        if not g.reviewer:
            return jsonify(success=False, error="请先登录报告所属账户"), 401

    @bp.route("/history/<int:history_id>/reviews", methods=["GET", "POST"])
    def copies(history_id):
        with session() as db, db.begin():
            owner = g.reviewer
            if request.method == "GET":
                return jsonify(success=True, branches=list_branches(db, owner, history_id))
            data = _body("request_id", base=False)
            branch = fork_report(db, owner, history_id, data.get("request_id"))
            return jsonify(success=True, view=view(db, files(), owner, branch))

    @bp.get("/reviews/<branch>")
    def get(branch):
        number = request.args.get("revision")
        if number is not None and (not number.isdecimal() or len(number) > 9 or int(number) < 1):
            raise ValueError("无效的复核版本")
        with session() as db:
            return jsonify(success=True, view=view(db, files(), g.reviewer, branch, int(number) if number else None))

    @bp.put("/reviews/<branch>/draft")
    def draft(branch):
        with session() as db, db.begin():
            stored = save_draft(db, g.reviewer, branch, _body("edits", "generation"))
            return jsonify(success=True, draft=stored)

    @bp.post("/reviews/<branch>/preview")
    def preview(branch):
        with session() as db:
            base = read_revision(db, g.reviewer, branch)
            data, _, _ = proposal(db, files(), g.reviewer, branch, base, _body("edits", "spatial", "undo_revision"))
            return jsonify(success=True, preview=data)

    @bp.post("/reviews/<branch>/apply")
    def confirm(branch):
        data = _body("edits", "spatial", "undo_revision", "preview_id", "request_id")
        with session() as db, db.begin():
            revision = apply(db, files(), g.reviewer, branch, data)
            return jsonify(success=True, view=view(db, files(), g.reviewer, branch, revision))

    @bp.post("/reviews/<branch>/rejudge/plan")
    @bp.post("/reviews/<branch>/rejudge")
    def rejudge(branch):
        disclose = request.path.endswith("/plan")
        extra = () if disclose else ("plan_id", "request_id", "send_ids")
        data = _body("cell_ids", "fields", "clue", *extra)
        model = analyzer(g.reviewer)
        with session() as db:
            plan, image = prepare(db, files(), g.reviewer, branch, model, data)
        if disclose:
            return jsonify(success=True, plan=plan)
        items = execute(session, branch, model, data, plan, image)
        return jsonify(success=True, items=items, base_revision=plan["base_revision"])

    register_detail(bp, _body, session, files, analyzer, fetch_tile, fetch_dem)
    register_handoff(bp, _body, session, files)
    return bp
