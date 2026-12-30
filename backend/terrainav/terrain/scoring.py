"""Deterministic evidence scoring. Inputs may be raw facts or an older scored record."""

THRESHOLD = 50
PROFILES = {"surface": "地表交界初查", "shore": "单期岸线初查", "relief": "地形坡度初查"}
COVERS = ("建筑", "道路", "植被", "水域", "裸地", "混合")
BOUNDARIES = ("未见", "单一", "多处")
FEATURES = ("未见", "零散", "集中")
REASONS = {
    "阴影": "建议换用光照条件不同的影像，或人工核对。",
    "遮挡": "建议换用其他时相的影像，或现场核对。",
    "分辨率不足": "需要更清晰的原始影像。仅放大或重复裁切不能增加细节。",
    "地物混杂": "建议局部详查。先核对原生像素，再决定是否细分。",
    "边界不清": "建议对照相邻格与原图，必要时局部详查。",
    "无法辨认": "建议人工复核，必要时补充现场记录。",
}
STATES = ("success", "abstained", "failed", "not_requested")
VISUAL_KEYS = ("cover", "boundary", "features")
DEM_KEYS = ("elevation", "slope")


def decision(items):
    statuses = {item["status"] for item in items}
    return next(s for s in ("not_requested", "abstained", "failed", "success") if s in statuses)


def retry_actions(visual, dem, profile):
    """Availability is field-specific even when an abstention dominates the headline."""
    actions = []
    if profile != "relief":
        if any(f["status"] == "not_requested" for f in visual):
            actions.append("image")
        elif any(f["status"] == "failed" for f in visual):
            actions.append("model")
    if any(f["status"] == "failed" for f in dem):
        actions.append("dem")
    return actions


def assess_cell(cell, visual, dem, profile):
    """Score a fresh copy. Do not carry contributions into an unscored revision."""
    facts = [{k: v for k, v in item.items() if k not in ("points", "maximum", "required")}
             for item in visual + dem]
    by_key = {f["key"]: f for f in facts}
    relief = profile == "relief"
    required = ("slope",) if relief else VISUAL_KEYS
    for f in facts:
        f["required"] = f["key"] in required
    fields = [by_key[key] for key in required]
    state = decision(fields)
    actions = retry_actions(visual, dem, profile)
    score = None
    missing = None
    quality = "complete"
    note = "必需指标有依据，可按分项贡献复核。"
    if state == "not_requested":
        quality, missing = "missing", "影像缺失"
        note = "没有完整影像，未请求模型。仅补取这一格的影像，成功后再判读。"
    elif state == "abstained":
        quality, missing = "insufficient", "证据不足"
        reason = next(f["reason"] for f in fields if f["status"] == state)
        note = REASONS.get(reason, "建议扩大观测范围或使用更精细的高程数据。")
    elif state == "failed":
        quality, missing = "failed", "处理失败"
        note = "重取本格高程样本。" if relief else "模型请求或返回校验失败。可单独重试本格。"
    else:
        if relief:
            slope = by_key["slope"]
            score = round(100 * min(1, slope["value"] / 40), 1)
            slope.update(points=score, maximum=100)
        else:
            for key, choices, cap in (("boundary", BOUNDARIES, 60), ("features", FEATURES, 40)):
                f = by_key[key]
                f.update(points=choices.index(f["value"]) * cap // 2, maximum=cap)
            score = sum(by_key[k]["points"] for k in ("boundary", "features"))
        if any(f["status"] != "success" for f in dem):
            quality = "partial"
            note = ("辅助高程数据不完整。补取高程不会调用视觉模型。" if "dem" in actions else
                    "当前尺度不能估算坡度。可见地物的评分依据仍然有效。")

    return dict(cell, cover=by_key["cover"]["value"], elevation_m=by_key["elevation"]["value"],
                slope_deg=by_key["slope"]["value"], score=score, missing=missing, facts=facts,
                status=state, model_status=decision(visual), quality=quality, recommendation=note,
                retry_actions=actions, retry=actions[0] if actions else None)
