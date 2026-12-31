"""No model session, map service or preview payload is needed to transfer an archived result."""
from flask import g, jsonify

from .catalog import catalog, load_source
from .decisions import decide
from .records import owned, previous, snapshot, store


def register(bp, body, session, files):
    @bp.post("/inspection_handoffs/catalog")
    def candidates():
        ref = body("source", base=False).get("source")
        with session() as db:
            result = catalog(db, g.reviewer, ref)
            result["previous"] = previous(db, g.reviewer, ref)
        return jsonify(success=True, catalog=result)

    @bp.post("/inspection_handoffs")
    def create_handoff():
        data = body("source", "choices", base=False)
        with session() as db, db.begin():
            board = catalog(db, g.reviewer, data.get("source"))
            draft = store(db, g.reviewer, decide(board, data.get("choices")))
        return jsonify(success=True, handoff=draft)

    @bp.get("/inspection_handoffs/<key>")
    def read_handoff(key):
        with session() as db:
            draft = owned(db, g.reviewer, key)
            result, _, _ = load_source(db, g.reviewer, draft["source"], latest=False)
            snap, start = snapshot(db, files(), g.reviewer, result)
        response = jsonify(success=True, handoff=draft, snapshot=snap, start=start)
        response.headers["Cache-Control"] = "private, no-store"
        return response
