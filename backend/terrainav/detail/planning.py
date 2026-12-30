"""A leaf contributes area once. The parent grid remains the ranking unit."""
from collections import Counter

import numpy as np

from terrainav.planning.candidates import select_candidates
from terrainav.review.projection import _route
from terrainav.terrain.scoring import STATES
from .geometry import area, rectangle


def _point(parent, layer=None, child=None):
    r, c = parent["row"], parent["col"]
    point = dict(cell_id=parent["id"], path=f'{parent["id"]:02d}', center=parent["center"],
                 row=r, col=c, position=[r+.5, c+.5])
    if child:
        x, y, xx, yy = child["pixel_window"]
        w, h = layer["image_size"]
        point.update(path=child["path"], center=child["center"], child_id=child["id"],
                     position=[r+(y+yy)/(2*h), c+(x+xx)/(2*w)])
    return point


def _start_known(parent, layer):
    if not layer:
        return parent["score"] is not None
    w, h = layer["image_size"]
    for child in layer["children"]:
        x, y, xx, yy = child["pixel_window"]
        if x <= w/2 < xx and y <= h/2 < yy:
            return child["score"] is not None
    return False


def _plan(data, representatives, averages):
    threshold = data["evidence"]["threshold"]
    chosen = select_candidates(averages, minimum=threshold)
    # Preserve the existing >=70 safeguard, without rewarding a dense patch
    # with 16 independent candidate slots.
    for pos, (_, best, _) in representatives.items():
        if best["score"] >= 70:
            chosen.setdefault(pos, "high_score")
    points = []
    for pos, reason in chosen.items():
        parent, best, layer = representatives[pos]
        label = "≥70 分补入" if reason == "high_score" else "高值聚类代表"
        point = _point(parent, layer, best if layer else None)
        if layer:
            label += f' · 子格 {point["path"]} · 有效面积均分 {averages[pos]:.1f}'
        points.append(dict(point, threat_score=best["score"], selection_reason=reason,
                           threat_reason=label + f' · 判读格分 {best["score"]}'))
    points.sort(key=lambda p: (-p["threat_score"], p["cell_id"]))
    for rank, point in enumerate(points, 1):
        point["rank"] = rank

    row, col = data["start_point"]
    origin = data["cells"][row*data["cols"]+col]
    start = _point(origin)
    layer = data["local"]["layers"].get(str(origin["id"]))
    route, length = [], 0.
    if points and _start_known(origin, layer):
        lookup = {tuple(start["position"]): start}
        for p in points:
            lookup.setdefault(tuple(p["position"]), p)
        order, length = _route(tuple(lookup))
        route = [lookup[p] for p in order]
    return dict(patrol_points=points, best_path_length=length, route=route,
                path_coords=[[p["row"], p["col"]] for p in route] or None,
                path_description=" -> ".join(p["path"] for p in route))


def effective(data, stored=None):
    local = data["local"]
    averages = np.full((data["rows"], data["cols"]), np.nan)
    representatives, counts = {}, Counter()
    total = known = weighted = 0.
    for parent in data["cells"]:
        layer = local["layers"].get(str(parent["id"]))
        cells = layer["children"] if layer else [parent]
        subtotal = contribution = 0.
        best = None
        for cell in cells:
            counts[cell["status"]] += 1
            a = cell["area_m2"] if layer else area(rectangle(parent))
            total += a
            if cell["score"] is None:
                continue
            contribution += cell["score"]*a
            subtotal += a
            if not best or cell["score"] > best["score"]:
                best = cell
        if best:
            known += subtotal
            weighted += contribution
            pos = (parent["row"], parent["col"])
            averages[pos] = round(contribution/subtotal, 6)
            representatives[pos] = (parent, best, layer)
    local["stats"] = dict(leaves=sum(counts.values()), scored=counts["success"], area_m2=total,
                          scored_area_m2=known, coverage=known/total, counts={s: counts[s] for s in STATES},
                          mean=weighted/known if known else None,
                          highest=max((c["score"] for _, c, _ in representatives.values()), default=None))
    plan = stored or _plan(data, representatives, averages)
    local["route"] = plan["route"]
    data.update({k: v for k, v in plan.items() if k != "route"})
    data.update(heatmap_url="", pathmap_url=None)
