"""
Pydantic schemas for K-Means Clustering endpoints.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class TrialResponse(BaseModel):
    trial: int
    seed: int
    inertia: Optional[float] = None
    n_iterations: Optional[int] = None
    converged: Optional[bool] = None
    is_best: bool = False

    class Config:
        from_attributes = True


class CentroidResponse(BaseModel):
    cluster_label: str
    z_jam_mengajar: float
    z_jam_ekuivalen: float
    mean_jam_mengajar: Optional[float] = None
    mean_jam_ekuivalen: Optional[float] = None
    member_count: Optional[int] = None

    class Config:
        from_attributes = True


class ClusteringRunResponse(BaseModel):
    id: int
    analysis_id: int
    created_by: int
    status: str
    n_clusters: int
    init_method: Optional[str] = None
    n_init_trials: Optional[int] = None
    max_iter: Optional[int] = None
    tol: Optional[float] = None
    random_state_base: Optional[int] = None
    best_trial: Optional[int] = None
    best_seed: Optional[int] = None
    best_inertia: Optional[float] = None
    n_iterations: Optional[int] = None
    converged: Optional[bool] = None
    total_data: Optional[int] = None
    error_message: Optional[str] = None
    result_path: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ClusteringRunListItem(BaseModel):
    id: int
    analysis_id: int
    analysis_name: Optional[str] = None
    dataset_name: Optional[str] = None
    status: str
    best_inertia: Optional[float] = None
    n_iterations: Optional[int] = None
    total_data: Optional[int] = None
    created_by_username: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AvailableAnalysis(BaseModel):
    id: int
    name: str
    dataset_name: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    total_rows: Optional[int] = None
    has_z_columns: bool = True
    has_clustering: bool = False
    clustering_run_id: Optional[int] = None

    class Config:
        from_attributes = True


class AccessGrantRequest(BaseModel):
    user_id: int
