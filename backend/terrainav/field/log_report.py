"""Printable timeline and observed durations. Never compare legs with different endpoints."""
from html import escape

ACTIONS = {"start":"出发", "pause":"暂停", "resume":"继续", "arrive":"到达", "skip":"跳过",
           "finish":"离开", "return":"已返回起点", "cancel":"取消任务"}
PHASES = {"running":"执行中", "paused":"已暂停", "completed":"已返程", "cancelled":"已取消"}


def text(x):
    return escape(str(x if x is not None else "—"), quote=True)


def tag(n, version):
    if version == 1:
        return f"格 {n}"
    return f"F-{n}" if n > 0 else f"T-{-n}"


def timeline(view, plan):
    if not view or view["manual"] or not view["events"]:
        return
    yield f"<h2>逐站记录 · {PHASES[view['state']]}</h2>"
    yield (f"<p>已离站 {len(view['finished'])}/{len(plan['visits'])} · "
           f"跳过 {len(view['skipped'])} 站 · 北京时间</p>")
    arrived = {e["point"] for e in view["events"] if e["action"] == "arrive"}
    missed = [tag(i, 3) for i in plan["visits"] if i not in arrived]
    if missed:
        yield "<p>未登记到站 · " + "、".join(missed) + "</p>"
    if view["current"] is not None:
        yield f"<p>已到站，尚未登记离站 · {tag(view['current'], 3)}</p>"
    for step in view["events"]:
        point = " " + tag(step["point"], 3) if step["point"] else ""
        note = " · " + text(step["note"]) if step["note"] else ""
        yield f"<p>{text(step['at'].replace('T', ' '))} · {ACTIONS[step['action']]}{point}{note}</p>"


def elapsed(actual, plan, mode):
    comparable = actual.get("completeRoute", True)
    delta = (f" · 较估算 {actual['differenceSeconds']/60:+.2f} 分钟" if comparable
             else " · 计划与实际到访点不同，未计算路线偏差")
    yield (f"<h2>现场实绩 · 北京时间</h2><p>{text(actual['departed'])} 至 {text(actual['returned'])} · "
           f"共 {actual['totalSeconds']/60:.2f} 分钟 · 行进 {actual['travelSeconds']/60:.2f} 分钟 · "
           f"检查 {actual['staySeconds']/60:.2f} 分钟 · 暂停 {actual.get('pauseSeconds', 0)/60:.2f} 分钟{delta}</p>")
    yield "<p>" + ("已超出限时" if actual["overBudget"] else "未超出限时" if mode != "all" else "任务不限时") + "</p>"

    def minutes(value, expected):
        result = f"{value/60:.2f} 分钟"
        return result + (f"（较计划 {(value-expected)/60:+.2f}）" if comparable else "")

    legs = {leg["to"]: leg for leg in plan["legs"]}
    for v in actual["visits"]:
        leg = legs[v["point"]]
        yield (f"<p>{tag(v['point'], 3)} · {text(v['arrival'])} 到达 · {text(v['finished'])} 完成<br>"
               f"行进 {minutes(v['travelSeconds'], leg['travel'])} · 检查 {minutes(v['staySeconds'], leg['dwell'])}</p>")
    yield f"<p>返程 {minutes(actual['returnSeconds'], legs[None]['travel'])}</p>"
