"""
SQLAlchemy ORM Models — all tables in one place.
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Float,
    ForeignKey, Text, Enum
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.core.database import Base


# ─────────────────────────── Enums ─────────────────────────────

class RoleEnum(str, enum.Enum):
    admin = "admin"
    user = "user"


class AnalysisStatusEnum(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


# ─────────────────────────── Models ────────────────────────────

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum), nullable=False, default=RoleEnum.user)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    datasets = relationship("Dataset", back_populates="uploader")
    analyses = relationship("Analysis", back_populates="creator")
    accessible_analyses = relationship(
        "UserAnalysisAccess",
        foreign_keys="UserAnalysisAccess.user_id",
        back_populates="user",
    )

    def __repr__(self):
        return f"<User id={self.id} username={self.username} role={self.role}>"


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    filename_original = Column(String(255), nullable=False)
    filename_internal = Column(String(255), nullable=False, unique=True)
    file_path = Column(String(500), nullable=False)
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    notes = Column(Text, nullable=True)

    # Relationships
    uploader = relationship("User", back_populates="datasets")
    analyses = relationship("Analysis", back_populates="dataset")

    def __repr__(self):
        return f"<Dataset id={self.id} filename={self.filename_original}>"


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        Enum(AnalysisStatusEnum),
        nullable=False,
        default=AnalysisStatusEnum.pending,
    )
    # Clustering parameters (stored when analysis runs)
    n_clusters = Column(Integer, nullable=True)
    max_iter = Column(Integer, nullable=True)
    random_state = Column(Integer, nullable=True)
    # Results summary (populated after completion)
    silhouette_score = Column(Float, nullable=True)
    result_path = Column(String(500), nullable=True)  # JSON/Excel export path
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    dataset = relationship("Dataset", back_populates="analyses")
    creator = relationship("User", back_populates="analyses")
    access_entries = relationship("UserAnalysisAccess", back_populates="analysis")

    def __repr__(self):
        return f"<Analysis id={self.id} name={self.name} status={self.status}>"


class RoleReference(Base):
    """
    Reference table: mapping jabatan (position/role title) to
    equivalent teaching hours used in preprocessing.
    """
    __tablename__ = "role_references"

    id = Column(Integer, primary_key=True, index=True)
    nama_jabatan = Column(String(255), nullable=False, unique=True)
    jam_ekuivalen = Column(Float, nullable=False)
    keterangan = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self):
        return (
            f"<RoleReference id={self.id} jabatan={self.nama_jabatan} "
            f"jam={self.jam_ekuivalen}>"
        )


class UserAnalysisAccess(Base):
    """
    Many-to-many: which analyses a regular user is allowed to view.
    Admin bypasses this table (full access).
    """
    __tablename__ = "user_analysis_access"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    granted_at = Column(DateTime(timezone=True), server_default=func.now())
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id], back_populates="accessible_analyses")
    analysis = relationship("Analysis", back_populates="access_entries")

    def __repr__(self):
        return f"<UserAnalysisAccess user={self.user_id} analysis={self.analysis_id}>"
