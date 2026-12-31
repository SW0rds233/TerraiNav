"""Versioned geographic edits share C.1's preview token and optimistic adoption."""
from copy import deepcopy

from . import regions


def footprint(edit):
    return edit.get("cell_ids", [edit["cell_id"]])


def state(record):
    return deepcopy(record.review.get("spatial", {"regions": [], "layers": {}}))


def propose(db, owner, branch, base, source, op):
    if not isinstance(op, dict):
        raise ValueError("请检查局部操作")
    spatial = state(base)
    kind = op.get("kind")
    layer = None
    if kind == "region":
        item = regions.save(db, owner, branch, base, source, spatial["regions"], op)
        ids = [m["cell_id"] for m in item["matches"]]
        affected = dict(region_id=item["id"], reason=item["reason"], origin=item["origin"])
    elif kind == "remove_region" and set(op) == {"kind", "region_id"}:
        item = next((r for r in spatial["regions"] if r["id"] == op["region_id"]), None)
        if not item:
            raise ValueError("区域已不存在")
        spatial["regions"].remove(item)
        ids = [m["cell_id"] for m in item["matches"]]
        affected = dict(region_id=item["id"], reason=item["reason"], origin=item["origin"])
    elif kind == "refine" and set(op) == {"kind", "study_id"}:
        from .studies import adoptable
        layer = adoptable(db, branch, base, op["study_id"])
        ids = [layer["parent_id"]]
        spatial["layers"][str(ids[0])] = layer
        affected = dict(study_id=layer["id"], reason=layer["reason"], origin=layer["source"])
    elif kind == "restore" and set(op) == {"kind", "parent_id"} and type(op["parent_id"]) is int:
        layer = spatial["layers"].pop(str(op["parent_id"]), None)
        if not layer:
            raise ValueError("本格尚未采用精细分析")
        ids = [op["parent_id"]]
        affected = dict(study_id=layer["id"], reason="恢复父格判读", origin="版本记录")
    else:
        raise ValueError("不支持的局部操作")
    field = "refinement" if layer else "region"
    edit = dict(action=kind, field=field, cell_id=ids[0], cell_ids=ids, actor=owner,
                revision=base.revision+1, **affected)
    outcome = dict(index=0, cell_id=ids[0], field=field, status="ready", detail="可采纳")
    return spatial, (base.observations, base.review.get("notes", {}), [edit], [outcome])


def undo(current, previous, touched):
    # The caller has already rejected all later revisions touching these parents.
    spatial, old = state(current), state(previous)
    for i in touched:
        key = str(i)
        spatial["layers"].pop(key, None)
        if key in old["layers"]:
            spatial["layers"][key] = old["layers"][key]
    def intersects(region):
        return any(hit["cell_id"] in touched for hit in region["matches"])
    kept = [r for r in spatial["regions"] if not intersects(r)]
    kept.extend(r for r in old["regions"] if intersects(r))
    spatial["regions"] = sorted(kept, key=lambda r: r["revision"])
    return spatial


def decorate(source, spatial, stored=None):
    if not spatial or not (spatial["regions"] or spatial["layers"]):
        return source
    local = dict(regions=spatial["regions"], layers={})
    for key, layer in spatial["layers"].items():
        annotations = regions.intersections(local["regions"], int(key), layer["children"])
        cells = [dict(c, annotations=annotations[c["id"]]) for c in layer["children"]]
        local["layers"][key] = dict(layer, children=cells)
    result = dict(source, local=local)
    if local["layers"]:
        from .planning import effective
        effective(result, stored)
    return result
