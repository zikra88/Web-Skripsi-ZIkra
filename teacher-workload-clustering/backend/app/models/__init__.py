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
    equivalence_formula_version = Column(String(50), nullable=True)
    equivalence_formula_text = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    dataset = relationship("Dataset", back_populates="analyses")
    creator = relationship("User", back_populates="analyses")
    access_entries = relationship("UserAnalysisAccess", back_populates="analysis")
    preprocessing_steps = relationship("AnalysisPreprocessingStep", back_populates="analysis", cascade="all, delete-orphan")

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
    kategori_jabatan = Column(String(50), nullable=True)
    posisi_detail = Column(String(100), nullable=True)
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


# ─────────────────────── Preprocessing Models ──────────────────────

class PreprocessingStepEnum(str, enum.Enum):
    validate    = "validate"
    clean       = "clean"
    normalize   = "normalize"
    equivalence = "equivalence"
    outlier     = "outlier"
    transform   = "transform"
    standardize = "standardize"


class StepStatusEnum(str, enum.Enum):
    pending     = "pending"
    running     = "running"
    completed   = "completed"
    needs_review = "needs_review"
    failed      = "failed"


class AnalysisPreprocessingStep(Base):
    """
    Tracks status and metadata for each of the 7 preprocessing steps
    within a given analysis run.
    """
    __tablename__ = "analysis_preprocessing_steps"

    id          = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    step        = Column(Enum(PreprocessingStepEnum), nullable=False)
    status      = Column(Enum(StepStatusEnum), nullable=False, default=StepStatusEnum.pending)
    # Metadata persisted as JSON text
    summary_json    = Column(Text, nullable=True)   # summary dict (counts, params, …)
    result_file     = Column(String(500), nullable=True)  # CSV/parquet path for step output
    error_message   = Column(Text, nullable=True)
    rows_in         = Column(Integer, nullable=True)
    rows_out        = Column(Integer, nullable=True)
    started_at      = Column(DateTime(timezone=True), nullable=True)
    completed_at    = Column(DateTime(timezone=True), nullable=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    analysis = relationship("Analysis", back_populates="preprocessing_steps")

    def __repr__(self):
        return f"<PreprocessingStep analysis={self.analysis_id} step={self.step} status={self.status}>"


class RoleAlias(Base):
    """
    Maps jabatan alias variants to canonical jabatan names.
    Shared across analyses (admin-managed).
    """
    __tablename__ = "role_aliases"

    id              = Column(Integer, primary_key=True, index=True)
    alias           = Column(String(500), nullable=False, unique=True)   # original text
    canonical       = Column(String(500), nullable=False)                # mapped name
    is_active       = Column(Boolean, default=True, nullable=False)
    created_by      = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    updated_at      = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    creator = relationship("User")

    def __repr__(self):
        return f"<RoleAlias '{self.alias}' → '{self.canonical}'>"


# ─────────────────────── Clustering Models ──────────────────────────

class ClusteringStatusEnum(str, enum.Enum):
    pending   = "pending"
    running   = "running"
    completed = "completed"
    failed    = "failed"


class ClusteringRun(Base):
    """
    One clustering execution. Linked to a completed preprocessing analysis.
    Multiple runs can exist for the same analysis without overwriting earlier results.
    """
    __tablename__ = "clustering_runs"

    id                = Column(Integer, primary_key=True, index=True)
    analysis_id       = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    created_by        = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Algorithm configuration (fixed by research)
    n_clusters        = Column(Integer, default=3, nullable=False)
    init_method       = Column(String(50), default="k-means++", nullable=False)
    n_init_trials     = Column(Integer, default=10, nullable=False)
    max_iter          = Column(Integer, default=300, nullable=False)
    tol               = Column(Float, default=0.0001, nullable=False)
    random_state_base = Column(Integer, default=42, nullable=False)
    # Best trial results
    best_trial        = Column(Integer, nullable=True)   # 1-10
    best_seed         = Column(Integer, nullable=True)
    best_inertia      = Column(Float, nullable=True)
    n_iterations      = Column(Integer, nullable=True)
    converged         = Column(Boolean, nullable=True)
    total_data        = Column(Integer, nullable=True)
    # Execution state
    status            = Column(Enum(ClusteringStatusEnum), nullable=False, default=ClusteringStatusEnum.pending)
    preprocessing_formula_version = Column(String(50), nullable=True)
    error_message     = Column(Text, nullable=True)
    result_path       = Column(String(500), nullable=True)
    started_at        = Column(DateTime(timezone=True), nullable=True)
    completed_at      = Column(DateTime(timezone=True), nullable=True)
    created_at        = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    analysis          = relationship("Analysis")
    creator           = relationship("User", foreign_keys=[created_by])
    trials            = relationship("ClusteringTrial", back_populates="run", cascade="all, delete-orphan")
    centroids         = relationship("ClusterCentroid", back_populates="run", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ClusteringRun id={self.id} analysis={self.analysis_id} status={self.status}>"


class ClusteringTrial(Base):
    """10 explicit K-Means initialisation trials — one row per trial."""
    __tablename__ = "clustering_trials"

    id           = Column(Integer, primary_key=True, index=True)
    run_id       = Column(Integer, ForeignKey("clustering_runs.id"), nullable=False)
    trial_number = Column(Integer, nullable=False)   # 1-10
    seed         = Column(Integer, nullable=False)
    inertia      = Column(Float, nullable=True)
    n_iterations = Column(Integer, nullable=True)
    converged    = Column(Boolean, nullable=True)
    is_best      = Column(Boolean, default=False)

    run = relationship("ClusteringRun", back_populates="trials")

    def __repr__(self):
        return f"<ClusteringTrial run={self.run_id} trial={self.trial_number} inertia={self.inertia}>"


class ClusterCentroid(Base):
    """Final centroid coordinates and summary statistics for each cluster in a run."""
    __tablename__ = "cluster_centroids"

    id                 = Column(Integer, primary_key=True, index=True)
    run_id             = Column(Integer, ForeignKey("clustering_runs.id"), nullable=False)
    cluster_label      = Column(String(10), nullable=False)   # C1, C2, C3
    z_jam_mengajar     = Column(Float, nullable=False)
    z_jam_ekuivalen    = Column(Float, nullable=False)
    mean_jam_mengajar  = Column(Float, nullable=True)
    mean_jam_ekuivalen = Column(Float, nullable=True)
    member_count       = Column(Integer, nullable=True)

    run = relationship("ClusteringRun", back_populates="centroids")

    def __repr__(self):
        return f"<ClusterCentroid run={self.run_id} cluster={self.cluster_label} count={self.member_count}>"


# ─────────────────────── Silhouette Evaluation ──────────────────────────────

class EvaluationStatusEnum(str, enum.Enum):
    pending   = "pending"
    running   = "running"
    completed = "completed"
    failed    = "failed"


class SilhouetteEvaluation(Base):
    """Stores the result of a Silhouette Score evaluation for a clustering run."""
    __tablename__ = "silhouette_evaluations"

    id                = Column(Integer, primary_key=True, index=True)
    clustering_run_id = Column(Integer, ForeignKey("clustering_runs.id"), nullable=False)
    created_by        = Column(Integer, ForeignKey("users.id"), nullable=False)
    status            = Column(Enum(EvaluationStatusEnum), nullable=False, default=EvaluationStatusEnum.pending)
    score_overall     = Column(Float, nullable=True)      # silhouette_score()
    score_min         = Column(Float, nullable=True)
    score_max         = Column(Float, nullable=True)
    n_negative        = Column(Integer, nullable=True)    # count of samples with score < 0
    n_evaluated       = Column(Integer, nullable=True)
    n_clusters        = Column(Integer, nullable=True)
    metric            = Column(String(20), default="euclidean")
    error_message     = Column(Text, nullable=True)
    result_path       = Column(String(500), nullable=True)
    started_at        = Column(DateTime(timezone=True), nullable=True)
    completed_at      = Column(DateTime(timezone=True), nullable=True)
    created_at        = Column(DateTime(timezone=True), server_default=func.now())

    clustering_run    = relationship("ClusteringRun")
    creator           = relationship("User", foreign_keys=[created_by])
    sample_results    = relationship("SilhouetteSampleResult", back_populates="evaluation", cascade="all, delete-orphan")
    cluster_statistics = relationship("SilhouetteClusterStatistic", back_populates="evaluation", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<SilhouetteEvaluation id={self.id} run={self.clustering_run_id} score={self.score_overall}>"


class SilhouetteSampleResult(Base):
    """Per-sample silhouette value for each data point in an evaluation."""
    __tablename__ = "silhouette_sample_results"

    id               = Column(Integer, primary_key=True, index=True)
    evaluation_id    = Column(Integer, ForeignKey("silhouette_evaluations.id"), nullable=False)
    row_index        = Column(Integer, nullable=False)   # original row order in cluster_results.csv
    nama_guru        = Column(String(500), nullable=True)
    nama_sekolah     = Column(String(500), nullable=True)
    cluster_label    = Column(String(10), nullable=False)
    z_jam_mengajar   = Column(Float, nullable=True)
    z_jam_ekuivalen  = Column(Float, nullable=True)
    silhouette_value = Column(Float, nullable=False)

    evaluation = relationship("SilhouetteEvaluation", back_populates="sample_results")

    def __repr__(self):
        return f"<SilhouetteSampleResult eval={self.evaluation_id} row={self.row_index} val={self.silhouette_value:.4f}>"


class SilhouetteClusterStatistic(Base):
    """Aggregate silhouette statistics per cluster label for an evaluation."""
    __tablename__ = "silhouette_cluster_statistics"

    id            = Column(Integer, primary_key=True, index=True)
    evaluation_id = Column(Integer, ForeignKey("silhouette_evaluations.id"), nullable=False)
    cluster_label = Column(String(10), nullable=False)   # C1, C2, C3
    member_count  = Column(Integer, nullable=False)
    score_mean    = Column(Float, nullable=True)
    score_min     = Column(Float, nullable=True)
    score_max     = Column(Float, nullable=True)

    evaluation = relationship("SilhouetteEvaluation", back_populates="cluster_statistics")

    def __repr__(self):
        return f"<SilhouetteClusterStatistic eval={self.evaluation_id} cluster={self.cluster_label} mean={self.score_mean}>"
