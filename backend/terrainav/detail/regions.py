"""Persist geographic masks, including the parts the operator excluded on the source grid."""
from models import EvidenceBranch, EvidenceRevision, History
from terrainav.review.edits import _date, text
from terrainav.review.repository import fingerprint
from terrainav.storage.reports import unpack
from terrainav.storage.versions import read_revision
from .geometry import fragments, overlaps, polygon

FIELDS = ("category", "reason", "origin", "valid_from", "valid_to")


def sources(db, owner, branch):
    query = (db.query(EvidenceBranch, EvidenceRevision, History.task_name)
             .join(EvidenceRevision, (EvidenceRevision.branch_id == EvidenceBranch.id)
                   & (EvidenceRevision.revision == EvidenceBranch.head_revision))
             .join(History, History.id == EvidenceBranch.history_id)
             .filter(EvidenceBranch.user_id == owner, History.user_id == owner, EvidenceBranch.id != branch)
             .order_by(EvidenceRevision.created_at.desc()))
    items = []
    for copy, record, name in query.limit(60):
        data = unpack(record.payload)
        if not isinstance(data, dict):
            continue
        for item in data["review"].get("spatial", {}).get("regions", []):
            reference = dict(branch_id=copy.id, revision=record.revision, region_id=item["id"])
            items.append(dict(reference=reference, name=name, category=item["category"], reason=item["reason"],
                              area_m2=item["area_m2"], grid=item["grid"], cells=[m["cell_id"] for m in item["matches"]]))
    return items


def _referenced(db, owner, ref):
    if (not isinstance(ref, dict) or set(ref) != {"branch_id", "revision", "region_id"}
            or type(ref["revision"]) is not int or not 1 <= ref["revision"] <= 10**9
            or not all(isinstance(ref[k], str) for k in ("branch_id", "region_id"))):
        raise ValueError("请选择来源版本和区域")
    rev = read_revision(db, owner, ref["branch_id"], ref["revision"])
    for item in rev.review.get("spatial", {}).get("regions", []):
        if item["id"] == ref["region_id"]:
            return item
    raise LookupError("区域记录不存在")


def match(db, owner, source, data):
    if ("geometry" in data) == ("reference" in data):
        raise ValueError("请选择新画的边界或之前保存的标注")
    prior = {}
    if "reference" in data:
        original = _referenced(db, owner, data["reference"])
        geometry = original["geometry"]
        rings = fragments(original["matches"])
        prior = {key: original[key] for key in FIELDS}
        prior.update(reference=data["reference"], previous_area_m2=original["area_m2"],
                     previous_cells=[m["cell_id"] for m in original["matches"]], previous_grid=original["grid"])
    else:
        geometry = data["geometry"]
        rings = [polygon(geometry, source["bounds"])]
    hits = overlaps(source["cells"], rings)
    if not hits:
        raise ValueError("标注与当前选区没有面积交叠")
    if sum(len(m["parts"]) for m in hits) > 2048:
        raise ValueError("交叠碎片过多，请从原始标注重新匹配")
    return dict(geometry=geometry, matches=hits, area_m2=sum(m["area_m2"] for m in hits),
                grid=[source["rows"], source["cols"]], snapshot_id=source["snapshot_id"], **prior)


def save(db, owner, branch, base, source, regions, op):
    if len(regions) >= 64:
        raise ValueError("该副本已有 64 个区域，请先整理不再使用的标注")
    allowed = {"kind", "excluded", "reference"} if "reference" in op else {"kind", "excluded", "geometry", *FIELDS}
    if set(op) - allowed:
        raise ValueError("区域意见不能写入地形字段或更改来源")
    item = match(db, owner, source, op)
    if "reference" not in op:
        if op.get("category") not in ("note", "clue", "must", "defer"):
            raise ValueError("区域标注仅支持意见、线索、暂缓或必查")
        item.update(category=op["category"], reason=text(op.get("reason"), "区域意见"),
                    origin=text(op.get("origin"), "资料来源", 100),
                    valid_from=_date(op.get("valid_from")), valid_to=_date(op.get("valid_to")))
        if item["valid_from"] and item["valid_to"] and item["valid_from"] > item["valid_to"]:
            raise ValueError("有效期结束日不能早于开始日")
    excluded = op.get("excluded", [])
    options = {m["cell_id"] for m in item["matches"]}
    if (not isinstance(excluded, list) or any(type(i) is not int or i not in options for i in excluded)
            or len(set(excluded)) != len(excluded) or len(excluded) >= len(options)):
        raise ValueError("请在交叠格内排除，并至少保留一格")
    item["matches"] = [m for m in item["matches"] if m["cell_id"] not in excluded]
    item.update(excluded=sorted(excluded), area_m2=sum(m["area_m2"] for m in item["matches"]))
    key = fingerprint([branch, op])[:24]
    if any(r["id"] == key for r in regions):
        raise ValueError("已保存相同标注")
    item.update(id=key, actor=owner, revision=base.revision+1)
    regions.append(item)
    return item


def intersections(regions, parent_id, children):
    """Only the actual overlapping child may display a note. Never copy it into evidence."""
    result = {child["id"]: [] for child in children}
    for region in regions:
        parts = [m for m in region["matches"] if m["cell_id"] == parent_id]
        if not parts:
            continue
        for hit in overlaps(children, fragments(parts)):
            result[hit["cell_id"]].append(dict(region_id=region["id"], fraction=hit["fraction"]))
    return result
