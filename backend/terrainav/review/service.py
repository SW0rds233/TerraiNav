"""Build an isolated proposal, then adopt the exact verified selection in one transaction."""
from copy import deepcopy

from models import EvidenceBranch
from terrainav.detail import layers
from terrainav.storage.versions import append_revision, read_revision, RevisionConflict
from .edits import decisions, shore_conflict, text
from .projection import changes, frozen_plan, project
from .repository import (advice_for, clear_submitted_draft, fingerprint, load_draft,
                         prior_submission, source_report)


def _material(files, db, owner, source):
    try:
        files.archived(db, owner, source["upload_url"])
        return True
    except OSError:
        return False


def _effective(source, record):
    return project(source, record.observations, planning=record.review.get("planning"))


def _summary(observations, notes):
    touched = {int(i) for i, values in notes.items() if values}
    touched.update(c["id"] for c in observations if any(f.get("review") for f in c["facts"]))
    pending = {int(i) for i, n in notes.items() if n.get("clue") or n.get("defer")}
    pending.update(c["id"] for c in observations if any(f.get("disputed") for f in c["facts"]))
    return dict(reviewed=sorted(touched), must=sorted(int(i) for i, n in notes.items() if n.get("must")),
                pending=sorted(pending))


def adopted_result(source, record):
    return layers.decorate(_effective(source, record), record.review.get("spatial"), record.review.get("leaf_plan"))


def view(db, files, owner, branch, revision=None):
    record = read_revision(db, owner, branch, revision)
    source = source_report(db, owner, record.history_id)
    notes = record.review.get("notes", {})
    head = db.get(EvidenceBranch, branch, populate_existing=True).head_revision
    return dict(branch_id=branch, history_id=record.history_id, source_revision=record.source_revision,
                revision=record.revision, parent_revision=record.parent_revision, created_at=record.created_at,
                head=head, result=adopted_result(source, record),
                image_available=_material(files, db, owner, source),
                edits=record.review.get("edits", []), notes=notes, undo_revision=record.review.get("undo_revision"),
                summary=_summary(record.observations, notes), draft=load_draft(db, branch) if head == record.revision else None)


def _undo(db, owner, branch, base, target, profile):
    if type(target) is not int or not 2 <= target <= base.revision:
        raise ValueError("请选择要撤销的复核版本")
    old = read_revision(db, owner, branch, target)
    previous = read_revision(db, owner, branch, target - 1)
    affected = old.review.get("edits", [])
    if not affected:
        raise ValueError("该版本没有可撤销的复核记录")
    touched = {i for item in affected for i in layers.footprint(item)}
    for number in range(target + 1, base.revision + 1):
        later = read_revision(db, owner, branch, number)
        if any(touched.intersection(layers.footprint(item)) for item in later.review.get("edits", [])):
            raise RevisionConflict("后续版本已修订相关格，请先核对或撤销后续修订")
    observations = deepcopy(base.observations)
    notes = deepcopy(base.review.get("notes", {}))
    edits = []
    for cell in sorted(touched):
        observations[cell - 1] = previous.observations[cell - 1]
        if profile == "shore" and shore_conflict(observations[cell - 1]):
            raise RevisionConflict("撤销后岸线证据发生冲突")
        notes.pop(str(cell), None)
        prior = previous.review.get("notes", {}).get(str(cell))
        if prior:
            notes[str(cell)] = prior
        edits.append(dict(cell_id=cell, action="undo", field="revision", actor=owner,
                          reason=f"撤销复核 v{target} 对本格的变更", origin="版本记录"))
    outcomes = [dict(index=i, status="ready", cell_id=e["cell_id"], field="revision",
                     detail=e["reason"]) for i, e in enumerate(edits)]
    return layers.undo(base, previous, touched), (observations, notes, edits, outcomes)


def proposal(db, files, owner, branch, base, body):
    if base.revision != body["base_revision"]:
        raise RevisionConflict("复核副本已有新版本，请重新载入")
    source = source_report(db, owner, base.history_id)
    before = _effective(source, base)
    target = body.get("undo_revision")
    spatial = base.review.get("spatial")
    if sum(key in body for key in ("undo_revision", "edits", "spatial")) != 1:
        raise ValueError("请单独提交撤销、局部操作或判据")
    if target is not None:
        spatial, outcome = _undo(db, owner, branch, base, target, source["evidence"]["profile"])
    elif "spatial" in body:
        spatial, outcome = layers.propose(db, owner, branch, base, source, body["spatial"])
    else:
        def lookup(key, cell, field):
            return advice_for(db, branch, base.revision, key, cell, field)
        outcome = decisions(source, base, body.get("edits"), owner, _material(files, db, owner, source), lookup)

    observations, notes, accepted, statuses = outcome
    result = project(source, observations, previous=before)
    review = dict(edits=accepted, notes=notes, undo_revision=target, planning=frozen_plan(result))
    if spatial and (spatial["regions"] or spatial["layers"]):
        review["spatial"] = spatial
    old_spatial = base.review.get("spatial")
    old_plan = base.review.get("leaf_plan")
    same_scores = before["threat_matrix"] == result["threat_matrix"]
    same_layers = (old_spatial or {}).get("layers") == (spatial or {}).get("layers")
    before = layers.decorate(before, old_spatial, old_plan)
    result = layers.decorate(result, spatial, old_plan if same_scores and same_layers else None)
    if result.get("local", {}).get("layers"):
        review["leaf_plan"] = dict(frozen_plan(result), route=result["local"]["route"])
    token = fingerprint([branch, base.revision, observations, review, statuses, result["threat_matrix"]])
    preview = dict(preview_id=token, base_revision=base.revision, result=result, outcomes=statuses,
                   edits=accepted, summary=_summary(observations, notes), notes=notes,
                   undo_revision=target, **changes(before, result))
    return preview, observations, review


def apply(db, files, owner, branch, body):
    request_id = text(body.get("request_id"), "操作编号", 64)
    base = read_revision(db, owner, branch)
    digest = fingerprint(body)
    replay = prior_submission(db, owner, branch, request_id, body["base_revision"], digest)
    if replay:
        return replay.revision
    preview, observations, review = proposal(db, files, owner, branch, base, body)
    if not review["edits"]:
        raise ValueError("没有可采纳的变更")
    if preview["preview_id"] != body.get("preview_id"):
        raise RevisionConflict("选择或证据已更新，请重新预览后再采纳")
    review["submission"] = digest
    number = append_revision(db, owner, branch, base.revision, request_id, observations, review=review)
    if "edits" in body:
        clear_submitted_draft(db, branch, base.revision, body["edits"], preview["outcomes"])
    return number
