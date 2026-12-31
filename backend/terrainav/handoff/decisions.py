"""Only explicit user decisions can create stops. Evidence fields are always server-owned."""


def _ids(values):
    if (not isinstance(values, list) or any(type(i) is not int or i <= 0 for i in values)
            or len(set(values)) != len(values)):
        raise ValueError("请核对设施编号和重复选择")
    return values


def decide(board, choices):
    items = {item["key"]: item for item in board["items"]}
    if not isinstance(choices, list) or len(choices) > len(items):
        raise ValueError("请核对候选清单")
    selected = {}
    order, required = {}, set()
    for entry in choices:
        if (not isinstance(entry, dict) or set(entry) != {"key", "action", "ids", "must", "reason"}
                or not isinstance(entry["key"], str) or entry["key"] not in items or entry["key"] in selected
                or entry["action"] not in ("assign", "exclude", "defer")
                or not isinstance(entry["reason"], str) or len(entry["reason"]) > 300):
            raise ValueError("只能逐项确认当前清单中的建议")
        item = items[entry["key"]]
        ids, must = _ids(entry["ids"]), _ids(entry["must"])
        if (bool(ids) != (entry["action"] == "assign") or not set(ids).issubset(item["options"])
                or not set(must).issubset(ids)):
            raise ValueError("请核对所选设施的归属、实际位置与可用范围")
        note = entry["reason"].strip()
        if not note and (entry["action"] == "exclude" or
                         (item["kind"] == "must" and (not ids or len(must) != len(ids)))):
            raise ValueError("请说明排除、暂缓必查或解除必查的理由")
        selected[entry["key"]] = dict(entry, reason=note)
        order.update(dict.fromkeys(ids))
        required.update(must)
    rows = []
    for key, item in items.items():
        choice = selected.get(key)
        if not choice and item["kind"] == "manual":
            continue
        decision = choice or dict(ids=[], must=[], action="defer" if item["kind"] == "defer" else "pending", reason="")
        # Do not freeze unselected facility options or arbitrary coordinates into the task.
        row = {k: v for k, v in item.items() if k not in ("options", "blocked")}
        rows.append(dict(row, ids=decision["ids"], must=decision["must"], action=decision["action"],
                         decision=decision["reason"], located=bool(item["options"]), unavailable=bool(item["blocked"])))
    if not rows:
        raise ValueError("暂无可带入的事项，请先补选设施或登记线索")
    return dict(source=board["source"], name=board["name"], items=rows, choices=list(selected.values()),
                points=list(order), must=[i for i in order if i in required])
