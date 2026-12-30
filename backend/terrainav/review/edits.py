"""Field-level decisions. A work order or a clue never supplies terrain evidence."""
from collections import Counter
from copy import deepcopy
from datetime import date
from math import isfinite

from terrainav.terrain.scoring import BOUNDARIES, COVERS, DEM_KEYS, FEATURES, VISUAL_KEYS


OPTIONS = dict(cover=COVERS, boundary=BOUNDARIES, features=FEATURES)
FACTS = VISUAL_KEYS + DEM_KEYS
NOTES = ("note", "clue", "must", "defer")
ACTIONS = ("confirm", "set", "dispute", "unlock", "add", "clear", "accept_ai", "reject_ai")
KEYS = {"cell_id", "field", "action", "reason", "origin", "observed_at", "due", "value",
        "applies", "lock", "unit", "scale_m", "advice_id", "enabled"}


class Conflict(ValueError):
    pass


def text(value, name, limit=600):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError(f"{name}须为 1 至 {limit} 个字符")
    return value.strip()


def _date(value):
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        raise ValueError("请填写有效日期或留空表示未知") from None


def validate_items(items, count, *, draft=False):
    if not isinstance(items, list) or not (0 if draft else 1) <= len(items) <= 96:
        raise ValueError("每次最多处理 96 项，请选择要处理的判据")
    for item in items:
        if (not isinstance(item, dict) or set(item) - KEYS or type(item.get("cell_id")) is not int
                or not 1 <= item["cell_id"] <= count or item.get("field") not in FACTS + NOTES
                or item.get("action") not in ACTIONS
                or any(type(item[k]) is not bool for k in ("applies", "lock", "enabled") if k in item)
                or any(v is not None and type(v) not in (str, int, float, bool) for v in item.values())
                or any(isinstance(v, str) and len(v) > 600 for v in item.values())
                or any(type(v) is float and not isfinite(v) for v in item.values())):
            raise ValueError("请检查格号、字段、操作或判据长度，不能提交分数或路线")


def _measurement(item):
    height = item["field"] == "elevation"
    unit, low, high = ("m", -12000, 10000) if height else ("°", 0, 90)
    value, scale = item.get("value"), item.get("scale_m")
    if (item.get("unit") != unit or type(value) not in (int, float) or not low <= value <= high
            or value == -9999 or type(scale) not in (int, float) or not 0 < scale <= 100000):
        raise ValueError(f"请核对实测值（{unit}）及正数采样跨度（m）")
    return value


def _update_fact(fact, item, profile, has_image, record):
    key, action = item["field"], item["action"]
    if profile == "relief" and key in VISUAL_KEYS:
        raise ValueError("地形坡度模板不判读可见地物")
    if action == "unlock":
        if not fact.get("locked"):
            raise ValueError("该字段没有锁定")
        fact["locked"] = False
        return
    if fact.get("locked"):
        raise Conflict("已锁定，需单独解除锁定并采纳后再修改")
    if action in ("confirm", "set", "accept_ai"):
        if not item.get("applies"):
            raise ValueError("请确认材料适用本格和当前时相")
        if key in VISUAL_KEYS and not has_image:
            raise ValueError("缺少可核对的影像，请先记录意见或必查事项")
        record.update(applies=True, lock=item.get("lock", False))
    if action == "dispute":
        fact.update(value=None, status="abstained", reason=record["reason"], evidence="",
                    source="人工待核实", review=record, disputed=True, locked=False)
    elif action == "confirm":
        if fact["status"] != "success":
            raise ValueError("当前没有可确认的值，请提供补充事实")
        record["value"] = fact["value"]
        fact.update(source="人工确认", review=record, locked=item.get("lock", False))
        return
    elif action in ("set", "accept_ai"):
        if action == "accept_ai":
            advice = record["advice"]
            value = advice["value"]
            if advice["verdict"] == "insufficient" or value is None:
                raise ValueError("证据仍不足，可保留争议或补充现场事实")
            source, evidence = "重判已采纳", advice["evidence"]
        else:
            source = "人工修正" if fact["status"] == "success" else "人工补全"
            value = item.get("value") if key in VISUAL_KEYS else _measurement(item)
            record["value"] = value
            if key in DEM_KEYS:
                record.update(unit=item["unit"], scale_m=item["scale_m"])
            evidence = record["reason"]
        if key in VISUAL_KEYS and value not in OPTIONS[key]:
            raise ValueError("取值不在当前模板中")
        fact.update(value=value, status="success", evidence=evidence, reason="", source=source,
                    locked=item.get("lock", False), review=record, disputed=False)
    else:
        raise ValueError("不支持该字段操作")
    for key in ("secondary", "samples_m", "span_m"):
        fact.pop(key, None)


def shore_conflict(record):
    fields = record["facts"]
    return fields[1]["value"] == "未见" and fields[2]["value"] in FEATURES[1:]


def decisions(source, base, items, owner, has_image, find_advice):
    validate_items(items, len(base.observations))
    observations = deepcopy(base.observations)
    notes = deepcopy(base.review.get("notes", {}))
    outcomes, accepted = [], []
    identities = Counter((i["cell_id"], i["field"]) for i in items if i.get("enabled", True))
    profile = source["evidence"]["profile"]
    for index, item in enumerate(items):
        cell, key, action = item["cell_id"], item["field"], item["action"]
        out = dict(index=index, cell_id=cell, field=key, status="ready", detail="可采纳")
        outcomes.append(out)
        if not item.get("enabled", True):
            out.update(status="skipped", detail="未选中")
            continue
        try:
            if identities[cell, key] > 1:
                raise Conflict("同格同项有多个判据，请只保留一项")
            record = dict(cell_id=cell, field=key, action=action, actor=owner, revision=base.revision + 1,
                          reason=text(item.get("reason"), "具体依据"),
                          origin=text(item.get("origin"), "来源", 100),
                          observed_at=_date(item.get("observed_at")))
            if key == "must" and action == "add":
                record["due"] = _date(item.get("due"))
            if key in NOTES:
                if action == "add":
                    notes.setdefault(str(cell), {})[key] = record
                elif action == "clear" and key in notes.get(str(cell), {}):
                    del notes[str(cell)][key]
                else:
                    raise ValueError("没有可取消的事项或操作无效")
            else:
                if action in ("accept_ai", "reject_ai") or (action == "dispute" and item.get("advice_id")):
                    advice = find_advice(item.get("advice_id"), cell, key)
                    record.update(advice_id=item["advice_id"], advice=advice)
                    if action == "accept_ai":
                        record["value"] = advice["value"]
                if action == "reject_ai":
                    notes.setdefault(str(cell), {})["rejected_" + key] = record
                else:
                    fact = observations[cell - 1]["facts"][FACTS.index(key)]
                    available = has_image and bool(source["cells"][cell - 1]["image_digest"])
                    _update_fact(fact, item, profile, available, record)
            accepted.append((out, record))
        except (Conflict, ValueError) as exc:
            out.update(status="conflict" if isinstance(exc, Conflict) else "failed", detail=str(exc))

    if profile == "shore":
        bad = {r["id"] for r in observations if shore_conflict(r)}
        for out, record in accepted:
            i, key = record["cell_id"], record["field"]
            if i in bad and key in ("boundary", "features") and record["action"] != "reject_ai":
                pos = FACTS.index(key)
                observations[i - 1]["facts"][pos] = base.observations[i - 1]["facts"][pos]
                out.update(status="conflict", detail="临岸地物与岸线判读冲突，请一并核对")
    changes = [item for out, item in accepted if out["status"] == "ready"]
    return observations, {k: v for k, v in notes.items() if v}, changes, outcomes
