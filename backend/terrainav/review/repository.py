"""Owner-scoped source material, separately versioned drafts and stored decisions."""
from datetime import timezone
import hashlib
import json

from sqlalchemy.exc import IntegrityError

from models import EvidenceBranch, EvidenceRevision, ReviewAdvice, ReviewDraft
from terrainav.storage.reports import owned_report, pack, unpack
from terrainav.storage.versions import RevisionConflict, read_revision
from .edits import Conflict, validate_items


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def source_report(db, owner, history_id):
    return unpack(owned_report(db, owner, history_id).payload)


def list_branches(db, owner, history_id):
    owned_report(db, owner, history_id)
    rows = (db.query(EvidenceBranch).filter_by(history_id=history_id, user_id=owner)
            .order_by(EvidenceBranch.created_at.desc()).all())
    return [dict(branch_id=r.id, revision=r.head_revision,
                 created_at=r.created_at.replace(tzinfo=timezone.utc).isoformat()) for r in rows]


def load_draft(db, branch_id):
    draft = db.get(ReviewDraft, branch_id, populate_existing=True)
    if not draft:
        return dict(generation=0, base_revision=None, edits=[])
    return dict(generation=draft.generation, base_revision=draft.base_revision, edits=unpack(draft.payload))


def save_draft(db, owner, branch_id, body):
    base = read_revision(db, owner, branch_id)
    edits, generation = body.get("edits"), body.get("generation")
    if type(generation) is not int or generation < 0:
        raise ValueError("缺少草稿版本")
    validate_items(edits, len(base.observations), draft=True)
    if base.revision != body["base_revision"]:
        raise RevisionConflict("采用版本已变化，请重新核对草稿")
    fields = dict(generation=generation + 1, base_revision=base.revision, payload=pack(edits))
    if not generation:
        try:
            db.add(ReviewDraft(branch_id=branch_id, **fields))
            db.flush()
        except IntegrityError:
            raise RevisionConflict("草稿已有更新，请重新读取") from None
    else:
        query = db.query(ReviewDraft).filter_by(branch_id=branch_id, generation=generation)
        if not query.update(fields, synchronize_session=False):
            raise RevisionConflict("草稿已有更新，请重新读取")
    return load_draft(db, branch_id)


def clear_submitted_draft(db, branch_id, base, edits, outcomes):
    draft = load_draft(db, branch_id)
    if draft["base_revision"] != base or draft["edits"] != edits:
        return
    pending = [edits[r["index"]] for r in outcomes if r["status"] != "ready"]
    db.query(ReviewDraft).filter_by(branch_id=branch_id, generation=draft["generation"]).update(
        dict(generation=draft["generation"] + 1, base_revision=base + 1, payload=pack(pending)),
        synchronize_session=False)


def prior_submission(db, owner, branch_id, request_id, base, body_hash):
    row = db.query(EvidenceRevision).filter_by(branch_id=branch_id, request_id=request_id).first()
    if not row:
        return None
    old = read_revision(db, owner, branch_id, row.revision)
    if old.parent_revision != base or old.review.get("submission") != body_hash:
        raise RevisionConflict("操作编号已用于其他内容")
    return old


def advice_for(db, branch_id, revision, key, cell, field):
    if not isinstance(key, str) or len(key) != 64:
        raise ValueError("请选择本版的重判建议")
    row = db.get(ReviewAdvice, key)
    if (not row or row.branch_id != branch_id or row.cell_id != cell
            or row.base_revision != revision or row.status != "complete"):
        raise Conflict("重判建议与本格或当前版本不符")
    data = unpack(row.payload)
    if field not in data["fields"]:
        raise ValueError("未请求此字段的重判")
    return dict(data["fields"][field], clue=data["clue"], model=data["model"])
