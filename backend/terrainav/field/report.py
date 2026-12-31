"""Standalone, escaped HTML. No tile service, login token or network resources are embedded."""
import re

from .records import positions
from .log_report import elapsed, tag, text, timeline


def report(row, data, items, actual, execution=None):
    title = text(row.name)
    output = [f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>{title} · 现场核验</title>
<style>body{{max-width:940px;margin:auto;padding:3em 5%;font:15px/1.7 system-ui;color:#162e42}}
h1,h2,h3{{line-height:1.35}}h2{{border-top:2px solid #258779;padding-top:1em;margin-top:2em}}
article, tr{{break-inside:avoid}}td,th{{border-bottom:1px solid #d3dee5;text-align:left;padding:.5em}}
table{{border-collapse:collapse;width:100%}}p,td{{overflow-wrap:anywhere;white-space:pre-wrap}}
small{{color:#4b6176}}img{{max-width:100%;max-height:430px}}</style><body>
<small>TerraiNav · 现场核验报告 / v{data['version']}</small><h1>{title}</h1>
<p>任务 {text(row.id)} · 保存于 {text(row.created_at.isoformat())} UTC</p>"""]
    plan = data.get("plan", {}).get("selected")
    if plan:
        cfg = data["planning"]
        mode = {"all": "例行全访", "timed": "限时巡查", "due": "到期复查"}[cfg["mode"]]
        limit = "不限时" if cfg["mode"] == "all" else text(data["budget"]) + " 分钟"
        output.append(f"<h2>冻结计划 · {mode}</h2><p>起点格 {text(data['start'])} · {limit} · "
                      f"{plan['metres']:.1f} 米 · 含返程 {plan['seconds']/60:.2f} 分钟 · 直连估算</p>")
        output.append("<table><tr><th>序号</th><th>到访点</th><th>位置</th><th>行进</th><th>检查</th></tr>")
        coords = positions(data)
        for idx, leg in enumerate(plan["legs"], 1):
            i = leg["to"]
            position = coords[i] if i else data["snapshot"]["cells"][data["start"]-1]["center"]
            name = tag(i, 3) if i else "返程"
            mark = " · 必查" if i in cfg["required"] else ""
            output.append(f"<tr><td>{idx}</td><td>{name}{mark}</td><td>{position[0]:.6f}, {position[1]:.6f}</td>"
                          f"<td>{leg['travel']/60:.2f} 分</td><td>{leg['dwell']} 秒</td></tr>")
        output.append("</table><p>顺延 " + ("、".join(tag(i, 3) for i in plan["deferred"]) or "无") + "</p>")
        for item in data.get("followups", []):
            output.append(f"<p>复查 #{item['id']} · {text(item['task'])} · 冻结时 {text(item['status'])} "
                          f"· 期限 {text(item['reviewDate'])}</p>")
    else:
        output.append("<p>旧版任务未冻结访问顺序。仅展示当时记录与后续核验。</p>")
    image = data["snapshot"].get("image")
    if isinstance(image, str) and re.fullmatch(r"data:image/png;base64,iVBORw0KGgo[A-Za-z0-9+/=]+", image):
        output.append(f'<img src="{image}" alt="归档地图快照">')
    else:
        output.append("<p>本任务没有可嵌入的 PNG 快照，保留点位和行程记录。</p>")
    if plan:
        output.extend(timeline(execution, plan))
        if actual:
            output.extend(elapsed(actual, plan, cfg["mode"]))
    output.append("<h2>逐项核验与后续处置</h2><small>按事项展示最新状态与历次回填，时间戳为 UTC。</small>")
    for item in items:
        label = tag(item["point"], data["version"])
        output.append(f"<article><h3>{label} · {text(item['name'])} · #{item['id']} "
                      f"{text(item['anomaly'] or '')} · {text(item['status'])}</h3>"
                      f"<p>来源 {text(item['task'])} · {text(item['originRun'])} · {text(item['label'])}<br>"
                      f"当前预约 {text(item['reviewDate'] or '无')} · "
                      f"本次{'已回填' if any(e['run'] == row.id for e in item['events']) else '未回填'}</p>")
        if item["evidence"]:
            ref = item["evidence"]["source"]
            output.append(f"<p>报告 {text(ref['history_id'])} · 初查 v{text(ref['source_revision'])} · "
                          f"复核副本 {text(ref['branch_id'])} · 版本 {text(ref['revision'])} · "
                          f"{text(item['evidence']['item']['key'])}</p>")
        for event in item["events"]:
            output.append(f"<p>v{event['revision']} · {text(event['recorded'] or '旧回填，时间未知')} · {text(event['task'])} · "
                          f"{text(event['status'])} · 判读反馈 {text(event['verdict'])} · "
                          f"预约 {text(event['reviewDate'] or '无')}<br>{text(event['note'])}</p>")
        output.append("</article>")
    return "".join(output) + "</body></html>"
