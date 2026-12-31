"""File references belong to server reports, never to arbitrary history URLs."""
import hashlib
from pathlib import Path
import re

from sqlalchemy import or_

from models import History, TerrainReport, TerrainReportFile


ROLES = ("upload_url", "heatmap_url", "pathmap_url")


def references(result, path):
    return bool(result and any(result.get(role) == path for role in ROLES))


class ReportFiles:
    def __init__(self, uploads, outputs):
        self.roots = {"/uploads/": Path(uploads), "/static/output/": Path(outputs)}

    def local_file(self, path):
        for prefix, root in self.roots.items():
            if path.startswith(prefix) and re.fullmatch(r"[A-Za-z0-9_-]+\.png", path[len(prefix):]):
                file = root / path[len(prefix):]
                if file.is_file() and not file.is_symlink():
                    return file
        raise FileNotFoundError("判读文件不可用")

    def manifest(self, result):
        files = []
        for role in ROLES:
            path = result[role]
            if path:
                content = self.local_file(path).read_bytes()
                files.append(TerrainReportFile(role=role, path=path, size_bytes=len(content),
                                               sha256=hashlib.sha256(content).hexdigest()))
        return files

    def archived(self, db, owner, path):
        """C reports without a manifest still require an owner-bound TerrainReport."""
        if not owner:
            raise FileNotFoundError
        record = (db.query(TerrainReportFile).join(TerrainReport).join(History)
                  .filter(History.user_id == owner, TerrainReportFile.path == path).first())
        if not record:
            old = (db.query(History.id).join(TerrainReport)
                   .filter(History.user_id == owner, ~TerrainReport.files.any(),
                           or_(History.input_image_url == path, History.heatmap_url == path,
                               History.route_url == path)).first())
            if not old:
                raise FileNotFoundError
        content = self.local_file(path).read_bytes()
        if record and (len(content) != record.size_bytes or hashlib.sha256(content).hexdigest() != record.sha256):
            raise FileNotFoundError("判读文件与归档摘要不符")
        return content
