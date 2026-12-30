"""Persist immutable, server-produced reports. Callers own the transaction."""
import gzip
import json
from datetime import datetime, timezone

from models import History, TerrainReport


def pack(value):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True).encode()
    return gzip.compress(raw, mtime=0)


def unpack(payload):
    return json.loads(gzip.decompress(payload))


def owned_report(db, owner, history_id):
    report = (db.query(TerrainReport).join(History)
              .filter(History.user_id == owner, History.id == history_id).one_or_none())
    if not report:
        raise LookupError("没有可读取的判读记录")
    return report


def archive_report(db, owner, task_id, revision, name, result, files):
    existing = (db.query(TerrainReport).join(History)
                .filter(History.user_id == owner, TerrainReport.snapshot_id == task_id,
                        TerrainReport.revision == revision).first())
    if existing:
        return existing.history_id
    if not result or result["snapshot_id"] != task_id or result["revision"] != revision:
        raise ValueError("待保存的分析版本已改变")

    meta = result["evidence"]
    label = f'{meta["label"]} · 版本 {revision} · 有效 {meta["counts"]["success"]}/{len(result["cells"])} 格'
    record = History(user_id=owner, task_name=name,
                     description=label + " · " + (result["path_description"] or "暂无路线"),
                     input_image_url=result["upload_url"], heatmap_url=result["heatmap_url"],
                     route_url=result["pathmap_url"], task_time=datetime.now(timezone.utc))
    db.add(record)
    db.flush()
    record.report_url = f"/api/history/{record.id}/terrain"
    db.add(TerrainReport(history_id=record.id, snapshot_id=task_id, revision=revision,
                         payload=pack(result), files=files.manifest(result)))
    db.flush()
    return record.id


def read_report(db, owner, history_id):
    report = owned_report(db, owner, history_id)
    return unpack(report.payload), db.get(History, history_id).task_name
