"""Immutable inspection drafts are independent of the editable evidence branch and saved runs."""
import base64
from time import time_ns

from sqlalchemy.exc import IntegrityError

from models import InspectionHandoff
from terrainav.review.repository import fingerprint
from terrainav.storage.reports import pack, unpack


def owned(db, owner, key):
    if not isinstance(key, str) or len(key) != 64:
        raise ValueError("无效的选点编号")
    row = db.query(InspectionHandoff).filter_by(user_id=owner, id=key).one_or_none()
    if not row:
        raise LookupError("找不到这份选点清单")
    return unpack(row.payload)


def previous(db, owner, ref):
    row = (db.query(InspectionHandoff).filter_by(user_id=owner, source_key=fingerprint(ref))
           .order_by(InspectionHandoff.last_selected_ns.desc(), InspectionHandoff.id.desc()).first())
    if row:
        return dict(id=row.id, choices=unpack(row.payload)["choices"])


def store(db, owner, draft):
    key = fingerprint(["handoff-v1", owner, draft])
    payload = dict(draft, id=key)
    existing = db.query(InspectionHandoff).filter_by(id=key, user_id=owner)
    # Re-selecting an older combination should reopen that selection, without rewriting its evidence.
    if existing.update({"last_selected_ns": time_ns()}, synchronize_session=False):
        return owned(db, owner, key)
    try:
        with db.begin_nested():
            db.add(InspectionHandoff(id=key, user_id=owner, history_id=draft["source"]["history_id"],
                                     source_key=fingerprint(draft["source"]), last_selected_ns=time_ns(),
                                     payload=pack(payload)))
            db.flush()
    except IntegrityError:
        return owned(db, owner, key)
    return payload


def snapshot(db, files, owner, data):
    try:
        raster = files.archived(db, owner, data["upload_url"])
    except OSError:
        return None, None
    cells = []
    for source in data["cells"]:
        cell = {k: source[k] for k in ("id", "nw", "se", "row", "col", "center", "cover", "elevation_m")}
        # A refusal, failed classifier or disputed field does not mean the tile was missing.
        cell["missing"] = None if source["image_digest"] else "影像缺失"
        cells.append(cell)
    row, col = data["start_point"]
    start = cells[row*data["cols"]+col]
    meta = data["evidence"]
    snap = dict(bounds=data["bounds"], rows=data["rows"], cols=data["cols"], cells=cells,
                zoom=meta["zoom"], image="data:image/png;base64," + base64.b64encode(raster).decode("ascii"),
                terrainProfile=meta["profile"])
    return snap, start["id"] if not start["missing"] else None


def attach(db, owner, record):
    """Resolve a minimal reference on save. Never accept client-authored evidence or lock lists."""
    ref = record.get("handoff")
    if (record["version"] not in (2, 3) or not isinstance(ref, dict) or set(ref) != {"id", "released"}
            or not isinstance(ref["released"], dict)):
        raise ValueError("核查清单须关联有效选点记录")
    draft = owned(db, owner, ref["id"])
    released = ref["released"]
    if (not set(released).issubset({str(i) for i in draft["must"]})
            or any(not isinstance(note, str) or not 0 < len(note.strip()) <= 300 for note in released.values())):
        raise ValueError("请说明本次解除必查的原因")
    if any(i not in record["points"] and str(i) not in released for i in draft["must"]):
        raise ValueError("请先明确解除必查，再移除对应设施")
    record["handoff"] = dict(draft, released=released)
