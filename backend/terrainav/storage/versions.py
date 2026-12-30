"""Branch-local evidence storage, with no dependency on live jobs or model sessions.

Call only from trusted application services inside a DB transaction. No browser
payload is accepted here. The immutable report retains geometry and raw images.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from models import EvidenceBranch, EvidenceRevision
from terrainav.terrain.scoring import DEM_KEYS, STATES, VISUAL_KEYS
from .reports import owned_report, pack, unpack


class RevisionConflict(Exception):
    """Refresh the base version, or reuse the original operation with its original inputs."""


@dataclass(frozen=True)
class Revision:
    history_id: int
    snapshot_id: str
    source_revision: int
    revision: int
    parent_revision: int | None
    observations: list
    review: dict
    created_at: str


def _savepoint(db):
    # SQLite's legacy driver can start a SAVEPOINT before it has sent BEGIN.
    # Releasing that first savepoint would commit even if the caller rolls back.
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    return db.begin_nested()


def _check_request(request_id):
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 64:
        raise ValueError("无效的操作编号")


def _observations(cells, count):
    """Keep provider evidence and field provenance. Never store client scores or routes."""
    if not count or len(cells) != count:
        raise ValueError("缺少完整的逐格证据")
    records = []
    for index, cell in enumerate(cells, 1):
        facts = cell.get("facts") or []
        if (cell.get("id") != index or tuple(f.get("key") for f in facts) != VISUAL_KEYS + DEM_KEYS
                or any(f.get("status") not in STATES for f in facts)):
            raise ValueError("分块与证据字段不匹配")
        raw = [{k: v for k, v in f.items() if k not in ("points", "maximum", "required")} for f in facts]
        records.append(dict(id=index, facts=raw))
    return records


def fork_report(db, owner, history_id, request_id):
    """Seed version 1 from a persisted report. Retry keys are scoped to the account."""
    _check_request(request_id)
    source = owned_report(db, owner, history_id)
    query = db.query(EvidenceBranch).filter_by(user_id=owner, request_id=request_id)
    existing = query.one_or_none()
    if not existing:
        data = unpack(source.payload)
        if (data.get("snapshot_id") != source.snapshot_id or data.get("revision") != source.revision
                or data.get("evidence", {}).get("version") != "evidence-v1"):
            raise ValueError("源报告缺少可核验的证据版本")
        observations = _observations(data.get("cells", []), data["rows"] * data["cols"])
        branch_id = uuid4().hex
        try:
            with _savepoint(db):
                db.add(EvidenceBranch(id=branch_id, user_id=owner, history_id=history_id,
                                      request_id=request_id, head_revision=1))
                db.flush()
                db.add(EvidenceRevision(branch_id=branch_id, revision=1, parent_revision=None,
                                        request_id=request_id, payload=pack(observations)))
            return branch_id
        except IntegrityError:
            existing = query.one_or_none()
            if not existing:
                raise
    if existing.history_id != history_id:
        raise RevisionConflict("操作编号已用于其他报告")
    return existing.id


def _owned_branch(db, owner, branch_id):
    branch = (db.query(EvidenceBranch).filter_by(id=branch_id, user_id=owner)
              .populate_existing().one_or_none())
    if not branch:
        raise LookupError("没有可读取的副本")
    return branch


def read_revision(db, owner, branch_id, revision=None):
    branch = _owned_branch(db, owner, branch_id)
    source = owned_report(db, owner, branch.history_id)
    number = branch.head_revision if revision is None else revision
    record = db.get(EvidenceRevision, (branch_id, number))
    if not record:
        raise LookupError("没有可读取的版本")
    data = unpack(record.payload)
    # Pre-C.1 payloads were bare observation lists.
    observations, review = (data, {}) if isinstance(data, list) else (data["observations"], data["review"])
    return Revision(branch.history_id, source.snapshot_id, source.revision, number,
                    record.parent_revision, observations, review,
                    record.created_at.replace(tzinfo=None).isoformat() + "Z")


def append_revision(db, owner, branch_id, expected, request_id, observations, *, review=None):
    """Advance the head once. Replays return the originally committed version."""
    _check_request(request_id)
    _owned_branch(db, owner, branch_id)
    if type(expected) is not int or expected < 1:
        raise ValueError("无效的基准版本")
    base = db.get(EvidenceRevision, (branch_id, expected))
    if not base:
        raise RevisionConflict("基准版本不存在")
    data = unpack(base.payload)
    count = len(data if isinstance(data, list) else data["observations"])
    normal = _observations(observations, count)
    if review is not None:
        normal = dict(observations=normal, review=review)
    head = db.query(EvidenceBranch).filter_by(id=branch_id, user_id=owner, head_revision=expected)
    operation = db.query(EvidenceRevision).filter_by(branch_id=branch_id, request_id=request_id)
    payload = pack(normal)
    with _savepoint(db):
        if not operation.first() and head.update({"head_revision": expected + 1}, synchronize_session=False) == 1:
            db.add(EvidenceRevision(branch_id=branch_id, revision=expected + 1, parent_revision=expected,
                                    request_id=request_id, payload=payload))
            db.flush()
            return expected + 1
        replay = operation.with_for_update().one_or_none()
        if replay and replay.parent_revision == expected and unpack(replay.payload) == normal:
            return replay.revision
        raise RevisionConflict("基准版本已改变或操作编号冲突")
