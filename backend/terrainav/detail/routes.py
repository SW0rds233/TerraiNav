"""Endpoints attached to the account-checked review blueprint."""
from hashlib import sha256

from flask import Response, g, jsonify, request

from terrainav.review.repository import source_report
from terrainav.storage.reports import unpack
from terrainav.storage.versions import RevisionConflict, read_revision
from . import regions, runs, studies


def context(db, branch, data):
    record = read_revision(db, g.reviewer, branch)
    if data["base_revision"] != record.revision:
        raise RevisionConflict("副本已更新，请重新核对区域和子格")
    return record, source_report(db, g.reviewer, record.history_id)


def display(study, base):
    if not study:
        return None
    cells = study["children"]
    notes = base.review.get("spatial", {}).get("regions", [])
    annotations = regions.intersections(notes, study["parent_id"], cells)
    return dict(study, children=[dict(c, annotations=annotations[c["id"]]) for c in cells])


def register(bp, body, session, files, analyzer, fetch_tile, fetch_dem):
    @bp.get("/reviews/<branch>/regions/sources")
    def sources(branch):
        with session() as db:
            read_revision(db, g.reviewer, branch)
            return jsonify(success=True, sources=regions.sources(db, g.reviewer, branch))

    @bp.post("/reviews/<branch>/regions/match")
    def match(branch):
        data = body("geometry", "reference")
        with session() as db:
            _, source = context(db, branch, data)
            return jsonify(success=True, match=regions.match(db, g.reviewer, source, data))

    @bp.post("/reviews/<branch>/refinements/plan")
    @bp.post("/reviews/<branch>/refinements/start")
    def start(branch):
        disclose = request.path.endswith("/plan")
        extra = () if disclose else ("request_id", "plan_id")
        data = body("parent_id", "size", "mode", "budget", "reason", *extra)
        with session() as db:
            base, source = context(db, branch, data)
            plan, parent, crop, state = studies.prepare(
                db, files(), g.reviewer, branch, base, source, analyzer(g.reviewer), data)
        if disclose:
            public = {k: v for k, v in plan.items() if k not in ("model_key", "generation", "samples")}
            return jsonify(success=True, plan=public, study=display(state["study"], base) if state else None)
        study = runs.begin(session, branch, plan, parent, crop, state, data, fetch_tile)
        return jsonify(success=True, study=display(study, base))

    @bp.post("/reviews/<branch>/refinements/step")
    @bp.post("/reviews/<branch>/refinements/pause")
    def step(branch):
        pause = request.path.endswith("/pause")
        data = body("study_id", "request_id", *(() if pause else ("child_id",)))
        with session() as db:
            base, source = context(db, branch, data)
        model = analyzer(g.reviewer)
        model_key = None if pause else studies.model_identity(source["evidence"]["profile"], g.reviewer, model)
        study = runs.advance(session, branch, data, model, model_key, fetch_dem, pause)
        return jsonify(success=True, study=display(study, base))

    @bp.get("/reviews/<branch>/refinements/<key>/image")
    def image(branch, key):
        with session() as db:
            read_revision(db, g.reviewer, branch)
            row = runs.lookup(db, branch, key)
            if not row or not row.raster:
                raise LookupError("精查影像不可用")
            if sha256(row.raster).hexdigest() != unpack(row.payload)["study"]["raster_digest"]:
                raise LookupError("精查影像不可用")
            return Response(row.raster, mimetype="image/png", headers={"Cache-Control": "private, no-store"})
