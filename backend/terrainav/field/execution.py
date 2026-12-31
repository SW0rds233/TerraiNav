"""Sequential on-site actions. A step and any timing or release are one transaction."""
import json

from models import ExecutionEvent, FieldAssignment, FieldEvent, InspectionTiming
from . import dispatch, progress
from .checks import Changed
from .elapsed import measure_log
from .timing import _minutes


def parse(body):
    if (not isinstance(body, dict) or set(body) - {"revision", "action", "point", "at", "note"}
            or type(body.get("revision")) is not int or body["revision"] < 0):
        raise ValueError("请核对执行版本和输入字段")
    action, point = body.get("action"), body.get("point")
    note = body.get("note", "")
    if not isinstance(note, str) or len(note) > 500 or not isinstance(action, str):
        raise ValueError("请核对操作，说明不能超过 500 字")
    if action in ("arrive", "finish", "skip"):
        if type(point) is not int or not point:
            raise ValueError("请指定本站编号")
    elif point is not None:
        raise ValueError("该操作不接受站点编号")
    _minutes(body.get("at"))
    return body["revision"], dict(action=action, at=body["at"], note=note.strip(), point=point)


def check_step(visits, view, step):
    action, point = step["action"], step["point"]
    if view["events"] and step["at"] < view["events"][-1]["at"]:
        raise ValueError("本次时刻不能早于上一步")
    if view["state"] == "ready":
        valid = {"start", "cancel"}
    elif view["state"] == "paused":
        valid = {"resume", "cancel"}
    elif view["state"] == "running":
        valid = {"pause", "cancel"}
        if view["current"] is not None:
            valid.add("finish")
            if action == "finish" and point != view["current"]:
                raise ValueError("请完成当前到访站")
        else:
            index = len(view["finished"]) + len(view["skipped"])
            if index == len(visits):
                valid.add("return")
            else:
                valid.update(("arrive", "skip"))
                if action in ("arrive", "skip") and point != visits[index]:
                    raise ValueError("请按冻结顺序登记到站或说明跳站原因")
    else:
        raise ValueError("本次任务已结束，不能继续执行")
    if action not in valid:
        raise ValueError("当前执行状态不支持此操作")
    if action in ("cancel", "skip") and not step["note"]:
        raise ValueError("跳站或取消前请说明原因")


def unfinished(db, run, point):
    recorded = (db.query(FieldEvent.issue_id).filter_by(run_id=run, point=point))
    return (db.query(FieldAssignment).filter_by(run_id=run, point=point)
            .filter(~FieldAssignment.issue_id.in_(recorded)).first() is not None)


def apply_step(db, owner, run, record, body):
    if record["version"] != 3 or not db.query(FieldAssignment.issue_id).filter_by(run_id=run).first():
        raise ValueError("逐站执行需要已开启核验的冻结路线")
    expected, step = parse(body)
    prior = progress.snapshot(db, run)
    view = prior["execution"]
    if view["revision"] != expected:
        if expected + 1 == view["revision"] and view["events"] and view["events"][-1] == step:
            return prior
        raise Changed
    check_step(record["plan"]["selected"]["visits"], view, step)
    action, point = step["action"], step["point"]
    if action == "start":
        dispatch.claim_existing(db, owner, run, record.get("fieldRefs", []))
    if action == "skip" and db.query(FieldEvent.issue_id).filter_by(run_id=run, point=point).first():
        raise ValueError("本站已有本次核验记录，请按到站、离站登记")
    if action == "finish" and not step["note"] and unfinished(db, run, point):
        raise ValueError("本站仍有未回填事项，请先回填或说明离站原因")
    db.add(ExecutionEvent(run_id=run, revision=expected + 1, **step))
    db.flush()
    if action == "return":
        actual = measure_log(record, view["events"] + [step])
        db.add(InspectionTiming(run_id=run, revision=1, payload=json.dumps(actual)))
    if action in ("return", "cancel"):
        dispatch.release(db, run)
    db.flush()
    return progress.snapshot(db, run)
