"""Actual local clock readings per frozen visit, separate from any estimate or field outcome."""
from datetime import datetime
import json

from models import ExecutionEvent, InspectionTiming
from .dispatch import release
from .checks import Changed


def latest(db, run):
    row = (db.query(InspectionTiming).filter_by(run_id=run)
           .order_by(InspectionTiming.revision.desc()).first())
    return json.loads(row.payload) if row else None


def _minutes(s):
    try:
        value = datetime.strptime(s, "%Y-%m-%dT%H:%M")
    except (ValueError, TypeError):
        raise ValueError("请按北京时间填写完整日期和时刻") from None
    if value.isoformat(timespec="minutes") != s:
        raise ValueError("请核对实际时刻格式")
    return value


def measure(record, body):
    if record["version"] != 3:
        raise ValueError("仅冻结路线可登记分段实绩")
    if not isinstance(body, dict) or type(body.get("revision")) is not int or body["revision"] < 0:
        raise ValueError("请核对实绩版本")
    selected = record["plan"]["selected"]
    entries = body.get("visits")
    if (not isinstance(entries, list) or len(entries) != len(selected["visits"])
            or any(not isinstance(v, dict) or type(v.get("point")) is not int for v in entries)
            or [v["point"] for v in entries] != selected["visits"]):
        raise ValueError("请按冻结顺序登记各站实绩")
    departed, returned = _minutes(body.get("departed")), _minutes(body.get("returned"))
    previous, steps = departed, []
    for value in entries:
        arrival, finished = _minutes(value.get("arrival")), _minutes(value.get("finished"))
        if arrival < previous or finished < arrival:
            raise ValueError("到达和完成时刻须按行程先后填写")
        steps.append(dict(point=value["point"], arrival=value["arrival"], finished=value["finished"],
                          travelSeconds=int((arrival-previous).total_seconds()),
                          staySeconds=int((finished-arrival).total_seconds())))
        previous = finished
    if returned < previous:
        raise ValueError("返程不能早于末站完成")
    stay = sum(v["staySeconds"] for v in steps)
    total = int((returned-departed).total_seconds())
    return dict(revision=body["revision"]+1, departed=body["departed"], returned=body["returned"],
                visits=steps, returnSeconds=int((returned-previous).total_seconds()), staySeconds=stay,
                travelSeconds=total-stay, totalSeconds=total, differenceSeconds=total-selected["seconds"],
                overBudget=record["planning"]["mode"] != "all" and total > 60*record["budget"])


def save(db, run, record, payload):
    mode = db.get(ExecutionEvent, (run, 1))
    if mode and mode.action != "manual":
        raise ValueError("本任务已有逐站记录，不能再用整程补录覆盖")
    result = measure(record, payload)
    current = latest(db, run)
    if current == result:
        return current
    if (current or {}).get("revision", 0) != payload["revision"]:
        raise Changed
    if not mode:
        db.add(ExecutionEvent(run_id=run, revision=1, action="manual", at=result["returned"], note="整程补录"))
    release(db, run)
    db.add(InspectionTiming(run_id=run, revision=result["revision"], payload=json.dumps(result)))
    return result
