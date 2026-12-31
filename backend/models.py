"""
数据库模型定义
账户、任务、证据、报告及巡查记录

优化记录：
- MEDIUMTEXT → Text 类型，移除 MySQL 方言依赖，兼容 SQLite/PostgreSQL/MySQL
- datetime.utcnow → datetime.now(timezone.utc)，修复 Python 3.12+ 弃用警告
"""

from sqlalchemy import Column, Integer, BigInteger, String, Date, DateTime, ForeignKey, Text, LargeBinary, Double, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGBLOB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

# 【优化】使用 timezone-aware UTC 函数，替代已弃用的 datetime.utcnow
def _utcnow():
    return datetime.now(timezone.utc)

Base = declarative_base()


class LoginSession(Base):
    __tablename__ = "login_sessions"
    digest = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires = Column(DateTime, nullable=False)


class InspectionRun(Base):
    __tablename__ = "inspection_runs"
    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)


class Facility(Base):
    __tablename__ = "inspection_facilities"
    __table_args__ = (UniqueConstraint("user_id", "request_id"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    request_id = Column(String(36), nullable=False)
    name = Column(String(60), nullable=False)
    items = Column(Text, nullable=False)
    lat = Column(Double, nullable=False)
    lng = Column(Double, nullable=False)

    def as_dict(self):
        return dict(id=self.id, name=self.name, items=self.items, lat=self.lat, lng=self.lng)


class RunFacility(Base):
    """Facility location in the grid at the time this run was saved."""
    __tablename__ = "inspection_run_facilities"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    facility_id = Column(Integer, ForeignKey("inspection_facilities.id"), primary_key=True)
    cell = Column(Integer, nullable=False)


class RunTemporaryPoint(Base):
    """Negative point IDs live only within one run. Schedules do not decompress archived maps."""
    __tablename__ = "inspection_run_temporary_points"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    point_id = Column(Integer, primary_key=True)
    cell = Column(Integer, nullable=False)


class InspectionResult(Base):
    __tablename__ = "inspection_results"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    point_id = Column(Integer, primary_key=True)
    point_name = Column(String(60), nullable=False)
    status = Column(String(20), nullable=False)
    note = Column(Text, nullable=False)
    review_date = Column(Date, index=True)
    revision = Column(Integer, nullable=False)

    def as_dict(self):
        return dict(point=self.point_id, status=self.status, note=self.note,
                    reviewDate=self.review_date.isoformat() if self.review_date else "",
                    revision=self.revision)


class FieldIssue(Base):
    """One independently actionable observation. Its original point and evidence never move."""
    __tablename__ = "field_issues"
    __table_args__ = (UniqueConstraint("origin_run", "origin_point", "source_key"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    origin_run = Column(String(36), ForeignKey("inspection_runs.id"), nullable=False)
    origin_point = Column(Integer, nullable=False)
    source_key = Column(String(180), nullable=False)
    facility_id = Column(Integer, ForeignKey("inspection_facilities.id"), index=True)
    cell = Column(Integer, nullable=False)
    point_name = Column(String(60), nullable=False)
    label = Column(Text, nullable=False)
    history_id = Column(Integer, index=True)
    evidence = Column(Text)
    status = Column(String(20), nullable=False, default="待核验")
    verdict = Column(String(20), nullable=False, default="未核实")
    anomaly = Column(Integer, nullable=False, default=0)
    review_date = Column(Date, index=True)
    note = Column(Text, nullable=False, default="")
    revision = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, default=_utcnow)


class FieldAssignment(Base):
    """A frozen visit may carry several existing issues without cloning their lifecycles."""
    __tablename__ = "field_assignments"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    issue_id = Column(Integer, ForeignKey("field_issues.id"), primary_key=True, index=True)
    point = Column(Integer, nullable=False)
    base_revision = Column(Integer, nullable=False)


class FieldDispatch(Base):
    """One live repeat visit per issue. Historical assignments are retained separately."""
    __tablename__ = "field_dispatches"
    issue_id = Column(Integer, ForeignKey("field_issues.id"), primary_key=True)
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), nullable=False, index=True)


class FieldEvent(Base):
    __tablename__ = "field_events"
    issue_id = Column(Integer, ForeignKey("field_issues.id"), primary_key=True)
    revision = Column(Integer, primary_key=True)
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), nullable=False, index=True)
    point = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)
    verdict = Column(String(20), nullable=False)
    note = Column(Text, nullable=False)
    review_date = Column(Date)
    # Pre-field aggregate results did not store a timestamp. Keep the original time unknown.
    recorded_at = Column(DateTime)


class ExecutionEvent(Base):
    """One ordered command per run revision. Real visit times are Beijing local minutes."""
    __tablename__ = "inspection_execution_events"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    revision = Column(Integer, primary_key=True)
    action = Column(String(12), nullable=False)
    point = Column(Integer)
    at = Column(String(16), nullable=False)
    note = Column(Text, nullable=False)
    recorded_at = Column(DateTime, nullable=False, default=_utcnow)


class InspectionTiming(Base):
    __tablename__ = "inspection_timing"
    run_id = Column(String(36), ForeignKey("inspection_runs.id"), primary_key=True)
    revision = Column(Integer, primary_key=True)
    payload = Column(Text, nullable=False)
    recorded_at = Column(DateTime, nullable=False, default=_utcnow)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    usertype = Column(String(20), default="user")
    created_at = Column(DateTime, default=_utcnow)

    # 关联历史记录
    histories = relationship("History", back_populates="user", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "usertype": self.usertype,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }


class TerrainReport(Base):
    """Private immutable evidence, excluded from history list queries."""
    __tablename__ = "terrain_reports"
    __table_args__ = (UniqueConstraint("snapshot_id", "revision"),)

    history_id = Column(Integer, ForeignKey("history.id", ondelete="CASCADE"), primary_key=True)
    snapshot_id = Column(String(32), nullable=False)
    revision = Column(Integer, nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)

    files = relationship("TerrainReportFile", cascade="all, delete-orphan")


class TerrainReportFile(Base):
    """Only server-generated reports may establish a private file reference."""
    __tablename__ = "terrain_report_files"
    history_id = Column(Integer, ForeignKey("terrain_reports.history_id", ondelete="CASCADE"), primary_key=True)
    role = Column(String(16), primary_key=True)
    path = Column(String(200), nullable=False, index=True)
    sha256 = Column(String(64), nullable=False)
    size_bytes = Column(Integer, nullable=False)


class EvidenceBranch(Base):
    """A private copy, rooted in a single immutable machine report."""
    __tablename__ = "evidence_branches"
    __table_args__ = (UniqueConstraint("user_id", "request_id"),)
    id = Column(String(32), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    history_id = Column(Integer, ForeignKey("terrain_reports.history_id", ondelete="RESTRICT"),
                        index=True, nullable=False)
    request_id = Column(String(64), nullable=False)
    head_revision = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class EvidenceRevision(Base):
    __tablename__ = "evidence_revisions"
    __table_args__ = (UniqueConstraint("branch_id", "request_id"),)
    branch_id = Column(String(32), ForeignKey("evidence_branches.id"), primary_key=True)
    revision = Column(Integer, primary_key=True)
    parent_revision = Column(Integer)
    request_id = Column(String(64), nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class ReviewDraft(Base):
    """One optimistic draft per branch, separate from the adopted revision."""
    __tablename__ = "review_drafts"
    branch_id = Column(String(32), ForeignKey("evidence_branches.id"), primary_key=True)
    base_revision = Column(Integer, nullable=False)
    generation = Column(Integer, nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class ReviewAdvice(Base):
    """A model suggestion is never an effective observation until explicitly adopted."""
    __tablename__ = "review_advice"
    id = Column(String(64), primary_key=True)
    branch_id = Column(String(32), ForeignKey("evidence_branches.id"), index=True, nullable=False)
    base_revision = Column(Integer, nullable=False)
    cell_id = Column(Integer, nullable=False)
    request_id = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class DetailStudy(Base):
    """Resumable work is isolated from frozen review revisions."""
    __tablename__ = "detail_studies"
    id = Column(String(64), primary_key=True)
    branch_id = Column(String(32), ForeignKey("evidence_branches.id"), index=True, nullable=False)
    base_revision = Column(Integer, nullable=False)
    generation = Column(Integer, nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)
    raster = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"))
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class InspectionHandoff(Base):
    """Immutable candidate decisions. The private report supplies the original snapshot."""
    __tablename__ = "inspection_handoffs"
    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    history_id = Column(Integer, ForeignKey("terrain_reports.history_id", ondelete="RESTRICT"),
                        index=True, nullable=False)
    source_key = Column(String(64), index=True, nullable=False)
    last_selected_ns = Column(BigInteger, nullable=False)
    payload = Column(LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class History(Base):
    __tablename__ = "history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    task_name = Column(String(200), nullable=False)
    # 【优化】使用 Text 替代 MEDIUMTEXT，兼容所有数据库方言
    description = Column(Text)
    input_image_url = Column(Text)
    heatmap_url = Column(Text)
    route_url = Column(Text)
    report_url = Column(Text)
    task_status = Column(String(50), default="completed")
    task_time = Column(DateTime)
    created_at = Column(DateTime, default=_utcnow, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    # 关联用户
    user = relationship("User", back_populates="histories")
    terrain_report = relationship("TerrainReport", uselist=False, cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "task_name": self.task_name,
            "description": self.description,
            "input_image_url": self.input_image_url,
            "heatmap_url": self.heatmap_url,
            "route_url": self.route_url,
            "report_url": self.report_url,
            "task_status": self.task_status,
            "task_time": self.task_time.isoformat() if self.task_time else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
