"""Project evidence onto the original grid. Display pixels never feed ranking."""
from collections import Counter
from functools import lru_cache

import numpy as np

from terrainav.planning.candidates import select_candidates
from terrainav.terrain.scoring import STATES, assess_cell


@lru_cache(maxsize=64)
def _route(points):
    # Identical inputs must yield the same proposal, including across process restarts.
    if len(points) == 1:
        return list(points), 0.
    from path import PathPlanner
    order, length = PathPlanner.ACO_TSP(points, rng=np.random.default_rng(1)).run()
    return [points[i] for i in order], float(length)


def _planning(source, cells, matrix, previous):
    scores = np.asarray(matrix, dtype=float)
    assigned = select_candidates(scores, minimum=source["evidence"]["threshold"])
    cols = source["cols"]
    points = []
    for (row, col), reason in assigned.items():
        cell = cells[row * cols + col]
        label = "≥70 分补入" if reason == "high_score" else "高值聚类代表"
        contributions = "，".join(f'{f["label"]} {f["points"]} 分' for f in cell["facts"] if "points" in f)
        points.append(dict(row=row, col=col, cell_id=cell["id"], threat_score=cell["score"],
                           selection_reason=reason, threat_reason=label + " · " + contributions))
    points.sort(key=lambda p: -p["threat_score"])
    for rank, point in enumerate(points, 1):
        point["rank"] = rank
    start = tuple(source["start_point"])
    earlier = {p["cell_id"] for p in previous["patrol_points"]}
    if not np.isfinite(scores[start]) or not assigned:
        path, length = None, 0.
    elif earlier == {p["cell_id"] for p in points} and previous["path_coords"]:
        path, length = previous["path_coords"], previous["best_path_length"]
    else:
        order, length = _route((start,) + tuple(sorted(p for p in assigned if p != start)))
        path = [list(p) for p in order]
    return dict(patrol_points=points, path_coords=path, best_path_length=length,
                path_description=" -> ".join(f"[{r},{c}]" for r, c in path or []))


def project(source, observations, *, previous=None, planning=None):
    profile = source["evidence"]["profile"]
    cells = []
    for original, record in zip(source["cells"], observations):
        facts = record["facts"]
        if not any("review" in fact for fact in facts):
            cells.append(original)
            continue
        cell = assess_cell(original, facts[:3], facts[3:], profile)
        cell["model_status"] = original["model_status"]
        # Provider retries only belong to the original active job.
        cell.update(retry=None, retry_actions=[])
        if cell["status"] == "abstained" and any(f.get("disputed") for f in facts):
            cell["recommendation"] = "必需项有争议，确认依据后再评分。"
        cells.append(cell)
    cols = source["cols"]
    matrix = [[c["score"] for c in cells[i:i + cols]] for i in range(0, len(cells), cols)]
    totals = Counter(c["status"] for c in cells)
    evidence = dict(source["evidence"], counts={k: totals[k] for k in STATES})
    result = dict(source, cells=cells, threat_matrix=matrix, evidence=evidence)
    if matrix != source["threat_matrix"]:
        if not planning and previous and matrix == previous["threat_matrix"]:
            planning = frozen_plan(previous)
        if not planning:
            planning = _planning(source, cells, matrix, previous or source)
        result.update(planning)
        # Raster exports describe the machine report and must not masquerade as revised maps.
        result.update(heatmap_url="", pathmap_url=None)
    return result


def frozen_plan(result):
    return {key: result[key] for key in ("patrol_points", "path_coords", "path_description", "best_path_length")}


def changes(before, after):
    def keys(data):
        return {p["cell_id"] for p in data["patrol_points"]}
    def centers(data):
        local = data.get("local", {})
        if "route" in local:
            return [p["center"] for p in local["route"]]
        return [data["cells"][r*data["cols"]+c]["center"] for r, c in data["path_coords"] or []]
    old, new = keys(before), keys(after)
    return {"added": sorted(new - old), "removed": sorted(old - new),
            "route_changed": centers(before) != centers(after)}
