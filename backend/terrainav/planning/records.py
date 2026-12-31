"""Resolve v3 inputs against owned records. Both preview and freeze run this same calculation."""
import math

from inspection import projected_bounds, location
from models import Facility
from terrainav.detail.geometry import contains_point
from terrainav.handoff.catalog import containing, load_source
from terrainav.handoff.records import attach
from terrainav.review.repository import fingerprint
from terrainav.field.followups import resolve_followups
from .solver import solve


def _number(n):
    return type(n) in (int, float) and math.isfinite(n)


def _grid(snapshot):
    rows, cols, cells = snapshot["rows"], snapshot["cols"], snapshot["cells"]
    if (type(rows) is not int or type(cols) is not int or not 1 <= rows <= 24 or not 1 <= cols <= 24
            or not isinstance(cells, list) or len(cells) != rows * cols):
        raise ValueError("请核对固定选区的行列数")
    left, top, right, bottom = projected_bounds(snapshot["bounds"], 0)
    for index, cell in enumerate(cells):
        r, c = divmod(index, cols)
        if (type(cell["id"]) is not int or cell["id"] != index+1
                or (cell["missing"] is not None and not isinstance(cell["missing"], str))):
            raise ValueError("网格编号或可用状态无效")
        for key, offset in (("nw", 0), ("center", 0.5), ("se", 1)):
            pair = cell[key]
            expected = location(left+(c+offset)*(right-left)/cols, top+(r+offset)*(bottom-top)/rows, 0)
            if (not isinstance(pair, list) or len(pair) != 2
                    or not all(_number(x) and abs(x-y) <= 1e-8 for x, y in zip(pair, expected))):
                raise ValueError("分块坐标与固定范围不一致，请重新核对选区")
    return cells


def _options(record):
    cfg, points = record["planning"], record["points"]
    if (not isinstance(cfg, dict) or set(cfg) != {"mode", "strategy", "objective", "dwell", "weights",
                                                 "required", "postponed"}
            or cfg["mode"] not in ("all", "timed", "due") or cfg["objective"] not in ("coverage", "value")
            or cfg["strategy"] not in ("smart", "entered", "nearest") or not isinstance(cfg["postponed"], dict)):
        raise ValueError("未知的规划目标、策略或约束")
    for key in ("points", "due", "required"):
        values = cfg[key] if key == "required" else record[key]
        if (not isinstance(values, list) or any(type(i) is not int or not 0 < abs(i) <= 2147483647 for i in values)
                or len(set(values)) != len(values) or not set(values).issubset(points)):
            raise ValueError("点位、到期或必查编号无效")
    if not 1 <= len(points) <= 576:
        raise ValueError("单次规划支持 1 至 576 处检查点")
    for key, maximum in (("dwell", 86400), ("weights", 100)):
        entries = cfg[key]
        if (not isinstance(entries, dict) or set(entries) != {str(i) for i in points}
                or any(type(v) is not int or not 1 <= v <= maximum for v in entries.values())):
            raise ValueError("每处停留须为 1 至 86400 秒，优先值为 1 至 100 的整数")
    if (not _number(record["speed"]) or not 0.01 <= record["speed"] <= 10000
            or not _number(record["budget"]) or not 0 < record["budget"] <= 1000000):
        raise ValueError("请核对行进速度与预算分钟数")
    return cfg


def _points(db, owner, record, cells, freeze):
    facility_ids = {i for i in record["points"] if i > 0}
    registry = {f.id: f.as_dict() for f in db.query(Facility).filter(
        Facility.user_id == owner, Facility.id.in_(facility_ids))}
    if set(registry) != facility_ids:
        raise ValueError("请核对所选设施的归属")
    if freeze:
        supplied = record["facilities"]
        if (not isinstance(supplied, list) or len(supplied) != len(registry)
                or any(type(f["id"]) is not int for f in supplied)
                or registry != {f["id"]: f for f in supplied}):
            raise ValueError("设施库与本次选点不一致")
        record["facilities"] = [registry[i] for i in record["points"] if i > 0]
    temporary = record["temporary"]
    if not isinstance(temporary, list) or len(temporary) != len(record["points"])-len(registry):
        raise ValueError("临时点与清单不一致")
    for p in temporary:
        if (not isinstance(p, dict) or set(p) != {"id", "lat", "lng", "issue"}
                or type(p["id"]) is not int or p["id"] >= 0 or p["id"] in registry
                or not _number(p["lat"]) or not _number(p["lng"])
                or (p["issue"] is not None and not isinstance(p["issue"], str))):
            raise ValueError("临时点编号、位置或关联事项无效")
        registry[p["id"]] = p
    if set(registry) != set(record["points"]):
        raise ValueError("存在错误或重复的临时点")
    occupied = {}
    for i, point in registry.items():
        cell = containing(cells, point["lat"], point["lng"])
        if not cell or cell["missing"]:
            raise ValueError("检查点不在有效选区内，或对应影像缺失")
        occupied[i] = cell["id"]
    return registry, occupied


def _in_scope(source, issue, p):
    cell = containing(source["cells"], p["lat"], p["lng"])
    if not cell or cell["id"] not in issue["cells"]:
        return False
    local = source.get("local", {})
    if issue["key"].startswith("region:"):
        return any(contains_point(part, [p["lat"], p["lng"]])
                   for region in local.get("regions", []) if "region:"+region["id"] == issue["key"]
                   for match in region["matches"] if match["cell_id"] == cell["id"] for part in match["parts"])
    if issue.get("path") and "/" in issue["path"]:
        child = containing(local["layers"][str(cell["id"])]["children"], p["lat"], p["lng"])
        return bool(child and any(pt.get("path") == issue["path"] and pt.get("child_id") == child["id"]
                                  for pt in source["patrol_points"]))
    return True


def _obligations(db, owner, record, cfg):
    brief = record.get("handoff", {})
    required = set(cfg["required"])
    releases = brief.get("released", {})
    if any(i not in required and str(i) not in releases for i in brief.get("must", [])):
        raise ValueError("原清单必查设施需保留或明确解除")
    pending = {i["key"]: i for i in brief.get("items", []) if i["action"] == "pending"}
    chosen = set()
    source = None
    for p in record["temporary"]:
        key = p["issue"]
        if key is None:
            continue
        if key not in pending or key in chosen:
            raise ValueError("只能关联尚未处理的独立事项")
        if source is None:
            source = load_source(db, owner, brief["source"], latest=False)[0]
        if not _in_scope(source, pending[key], p):
            raise ValueError(f"T-{abs(p['id'])} 不在原事项的有效范围内，请重新定位或取消关联")
        if pending[key]["kind"] == "must" and p["id"] not in required:
            raise ValueError("临时点已关联必查事项，须保留必查")
        chosen.add(key)
    outstanding = {k for k, i in pending.items() if i["kind"] == "must"} - chosen
    postponed = cfg["postponed"]
    if not set(postponed) <= outstanding or any(
            not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 300 for reason in postponed.values()):
        raise ValueError("请填写尚未定位的必查事项暂缓理由")
    return sorted(outstanding-set(postponed))


def calculate(db, owner, record, *, freeze=False, run_id=None):
    if type(record["version"]) is not int or record["version"] != 3 or "plan" in record:
        raise ValueError("请使用当前版本的巡查草稿，路线由服务器生成")
    cfg = _options(record)
    cells = _grid(record["snapshot"])
    start = record["start"]
    if type(start) is not int or not 1 <= start <= len(cells) or cells[start-1]["missing"]:
        raise ValueError("请选择可用起点")
    if "handoff" in record:
        attach(db, owner, record)
    points, occupied = _points(db, owner, record, cells, freeze)
    pending = _obligations(db, owner, record, cfg)
    followups = resolve_followups(db, owner, record, freeze, run_id)
    eligible = set(record["due"]) | set(cfg["required"]) if cfg["mode"] == "due" else set(points)
    stops = {i: [points[i]["lat"], points[i]["lng"]] for i in record["points"] if i in eligible}
    answer = solve(cells[start-1]["center"], stops, record["speed"], record["budget"], cfg)
    if pending:
        answer.update(status="unlocated", selected=None, choices={}, trials=[], steps=[], unlocked=None, minimum=None)
    answer["pending"] = pending
    source = record.get("handoff", {})
    inputs = {k: record[k] for k in ("start", "points", "due", "speed", "budget", "temporary", "planning")}
    if followups:
        inputs["followups"] = followups
    grid = record["snapshot"]
    answer["key"] = fingerprint([owner, inputs, source.get("id"), source.get("released"), grid["bounds"],
                                 grid["rows"], grid["cols"], cells[start-1]["center"],
                                 [[i, points[i]["lat"], points[i]["lng"], occupied[i]] for i in record["points"]],
                                 answer])
    return answer, occupied
