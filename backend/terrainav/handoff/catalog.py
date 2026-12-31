"""Build selectable work from frozen report evidence and the owner's live facility coordinates."""
from collections import defaultdict
import re

from models import Facility
from terrainav.detail.geometry import contains_point
from terrainav.review.service import adopted_result
from terrainav.storage.reports import read_report
from terrainav.storage.versions import RevisionConflict, read_revision


def load_source(db, owner, ref, *, latest=True):
    if (not isinstance(ref, dict) or set(ref) != {"history_id", "snapshot_id", "source_revision", "branch_id", "revision"}
            or any(type(ref[k]) is not int or not 1 <= ref[k] <= 2**31-1 for k in ("history_id", "source_revision"))
            or not isinstance(ref["snapshot_id"], str)):
        raise ValueError("请指定已归档的地形证据版本")
    branch, number = ref["branch_id"], ref["revision"]
    data, name = read_report(db, owner, ref["history_id"])
    if data["snapshot_id"] != ref["snapshot_id"] or data["revision"] != ref["source_revision"]:
        raise RevisionConflict("地形来源已变化，请重新审阅")
    if branch is None and number is None:
        return data, {}, name
    if (not isinstance(branch, str) or not re.fullmatch("[0-9a-f]{32}", branch)
            or type(number) is not int or not 1 <= number <= 2**31-1):
        raise ValueError("请选择有效的复核副本和版本")
    record = read_revision(db, owner, branch, None if latest else number)
    if record.history_id != ref["history_id"] or record.revision != number:
        raise RevisionConflict("复核版本已变化，请核对最新采用版。已带入的任务仍保留原版本")
    return adopted_result(data, record), record.review.get("notes", {}), name


def containing(cells, lat, lng):
    # First row-major match owns a shared edge, consistent with v2 inspection history.
    return next((c for c in cells if c["se"][0] <= lat <= c["nw"][0]
                 and c["nw"][1] <= lng <= c["se"][1]), None)


def _registry(db, owner, data):
    box = data["bounds"]
    rows = (db.query(Facility).filter(Facility.user_id == owner,
            Facility.lat.between(box["south"], box["north"]),
            Facility.lng.between(box["west"], box["east"])).order_by(Facility.id))
    for f in rows:
        cell = containing(data["cells"], f.lat, f.lng)
        if cell:
            yield dict(**f.as_dict(), cell_id=cell["id"], available=bool(cell["image_digest"]))


def catalog(db, owner, ref):
    data, notes, name = load_source(db, owner, ref)
    registry = list(_registry(db, owner, data))
    by_cell = defaultdict(list)
    for f in registry:
        by_cell[f["cell_id"]].append(f)
    items = []
    local = data.get("local", {})
    cells = data["cells"]

    def add(key, kind, ids, reason, origin, score=None, *, match=None, **extra):
        hits = [f for i in ids for f in by_cell[i] if match is None or match(f)]
        items.append(dict(key=key, kind=kind, cells=ids, reason=reason, origin=origin, score=score,
                          options=[f["id"] for f in hits if f["available"]],
                          blocked=[f["id"] for f in hits if not f["available"]], **extra))

    for cell in cells:
        i = cell["id"]
        for kind in ("must", "clue", "defer", "note"):
            record = notes.get(str(i), {}).get(kind)
            if record:
                add(f"cell:{i}:{kind}", kind, [i], record["reason"], record["origin"], cell["score"],
                    due=record.get("due"), observed_at=record.get("observed_at"))
        for fact in cell["facts"]:
            if fact.get("disputed"):
                detail = fact["review"]
                add(f'dispute:{i}:{fact["key"]}', "dispute", [i], fact["label"] + " · " + detail["reason"],
                    detail["origin"], cell["score"])
    for region in local.get("regions", []):
        parts = {m["cell_id"]: m["parts"] for m in region["matches"]}
        def inside(f):
            return any(contains_point(p, [f["lat"], f["lng"]]) for p in parts[f["cell_id"]])
        add("region:" + region["id"], region["category"], list(parts), region["reason"], region["origin"],
            match=inside, area_m2=region["area_m2"], valid_from=region["valid_from"], valid_to=region["valid_to"])
    for point in data["patrol_points"]:
        i = point["cell_id"]
        path = point.get("path", f"{i:02d}")
        match = None
        if point.get("child_id"):
            children = local["layers"][str(i)]["children"]
            def match(f):
                child = containing(children, f["lat"], f["lng"])
                return child is not None and child["id"] == point["child_id"]
        add("auto:" + path, "auto", [i], point["threat_reason"], data["evidence"]["label"],
            point["threat_score"], path=path, rank=point["rank"], match=match)
    for cell in cells:
        i = cell["id"]
        if by_cell[i]:
            add(f"manual:{i}", "manual", [i], "从本格设施库补选", "人工选点", cell["score"])
    return dict(source=ref, name=name, facilities=registry, items=items)
