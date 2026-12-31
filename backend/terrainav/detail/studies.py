"""Cost disclosure, evidence sufficiency and immutable adoption of local analyses."""
from hashlib import sha256

from terrain_evidence import PROMPT_VERSION
from terrainav.review.edits import text
from terrainav.review.repository import fingerprint
from terrainav.storage.reports import unpack
from terrainav.storage.versions import RevisionConflict
from . import runs, sampling


def model_identity(profile, owner, model):
    if profile == "relief":
        return None
    if not model or getattr(model, "account_id", None) != owner:
        raise ValueError("请连接本账户模型后核对调用清单")
    return fingerprint([model.model, str(getattr(model, "base_url", "")), PROMPT_VERSION])


def prepare(db, files, owner, branch, base, source, model, data):
    cell_id, size = data.get("parent_id"), data.get("size")
    budget, mode = data.get("budget"), data.get("mode")
    if (type(cell_id) is not int or not 1 <= cell_id <= len(source["cells"]) or type(size) is not int
            or size not in (2, 4) or mode not in ("original", "higher") or type(budget) is not int or not 0 <= budget <= 16):
        raise ValueError("请选择有效父格、2×2 或 4×4 细分、取图方式和 0 至 16 次调用上限")
    reason = text(data.get("reason"), "精查目的", 300)
    parent = source["cells"][cell_id-1]
    crop = sampling.original(db, files, owner, source, parent)
    plan = sampling.inspect(source, parent, size, mode, crop)
    profile = plan["profile"]
    model_key = model_identity(profile, owner, model)
    key = fingerprint(["detail-v1", branch, base.revision, cell_id, parent["image_digest"], size, mode, model_key])
    row = runs.lookup(db, branch, key)
    state = unpack(row.payload) if row else None
    study = state["study"] if state else None
    active = base.review.get("spatial", {}).get("layers", {}).get(str(cell_id))
    if active and active["mode"] == mode and active["size"] == size and active["model"] == (
            model.model if model_key else None):
        plan["blocked"] = "本格已采用同源同尺度判读，请查看已有子格或改用其他尺度"
    if state and state["pending"] and not runs.stale(row):
        plan["blocked"] = "一格正在请求中，完成后再核对剩余范围"
    if study:
        plan.update(captured_at=study["captured_at"], tiles=0)

    cells = study["children"] if study else [{} for _ in range(size**2)]
    remaining = [i for i, child in enumerate(cells, 1) if runs.needs_retry(child)]
    scheduled, calls, samples = [], 0, 0
    if not plan["blocked"]:
        for i in remaining:
            child = cells[i-1]
            image = runs.needs_image(child, profile)
            if image and calls >= budget:
                continue
            calls += int(image)
            scheduled.append(i)
            if "facts" not in child or any(f["status"] == "failed" for f in child["facts"][3:]):
                samples += plan["samples"][i-1]
        if remaining and not scheduled:
            plan["blocked"] = "本批模型预算为零，请调整上限"
    plan.update(study_id=key, base_revision=base.revision, snapshot_id=source["snapshot_id"],
                parent_id=cell_id, size=size, mode=mode, budget=budget, reason=reason,
                model=model.model if model_key else None, model_key=model_key,
                prompt_version=PROMPT_VERSION if model_key else None, rule_version=source["evidence"]["version"],
                generation=row.generation if row else 0, remaining=remaining, scheduled=scheduled,
                calls=calls, dem_samples=samples, previous_calls=study["calls"] if study else 0)
    plan["plan_id"] = fingerprint(plan)
    return plan, parent, crop, state


def adoptable(db, branch, base, key):
    row = runs.lookup(db, branch, key)
    if not row or row.base_revision != base.revision:
        raise RevisionConflict("子格结果与本版不符")
    study = unpack(row.payload)["study"]
    if study["status"] != "complete" or study["snapshot_id"] != base.snapshot_id:
        raise RevisionConflict("还有未完成、失败或未能评分的子格，请先查看结果")
    if row.raster and sha256(row.raster).hexdigest() != study["raster_digest"]:
        raise RevisionConflict("精查原图发生变化，保留现有版本")
    return study
