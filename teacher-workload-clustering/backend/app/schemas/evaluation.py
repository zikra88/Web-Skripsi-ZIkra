"""
Pydantic schemas for Silhouette Score evaluation endpoints.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


# ─────────────────────── evaluation response ────────────────────

class EvaluationRunResponse(BaseModel):
    id: int
    clustering_run_id: int
    status: str
    score_overall: Optional[float] = None
    score_min: Optional[float] = None
    score_max: Optional[float] = None
    n_negative: Optional[int] = None
    n_evaluated: Optional[int] = None
    n_clusters: Optional[int] = None
    metric: Optional[str] = None
    error_message: Optional[str] = None
    result_path: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    created_by: Optional[int] = None

    model_config = {"from_attributes": True}


class EvaluationListItem(BaseModel):
    id: int
    clustering_run_id: int
    status: str
    score_overall: Optional[float] = None
    n_evaluated: Optional[int] = None
    n_clusters: Optional[int] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    # enriched fields
    analysis_id: Optional[int] = None
    analysis_name: Optional[str] = None
    dataset_name: Optional[str] = None
    created_by_username: Optional[str] = None

    model_config = {"from_attributes": True}


# ─────────────────────── available runs ─────────────────────────

class AvailableClusteringRun(BaseModel):
    run_id: int
    analysis_id: int
    analysis_name: Optional[str] = None
    dataset_name: Optional[str] = None
    clustering_date: Optional[datetime] = None
    total_data: Optional[int] = None
    has_evaluation: bool = False
    latest_evaluation_id: Optional[int] = None
    latest_evaluation_score: Optional[float] = None

    model_config = {"from_attributes": True}


# ─────────────────────── cluster statistics ─────────────────────

class ClusterStatisticResponse(BaseModel):
    evaluation_id: int
    cluster_label: str
    member_count: int
    score_mean: Optional[float] = None
    score_min: Optional[float] = None
    score_max: Optional[float] = None

    model_config = {"from_attributes": True}


# ─────────────────────── sample results ─────────────────────────

class SampleResultResponse(BaseModel):
    evaluation_id: int
    row_index: int
    nama_guru: Optional[str] = None
    nama_sekolah: Optional[str] = None
    cluster_label: str
    z_jam_mengajar: Optional[float] = None
    z_jam_ekuivalen: Optional[float] = None
    silhouette_value: float

    model_config = {"from_attributes": True}


# ─────────────────────── interpretation ─────────────────────────

class InterpretationResponse(BaseModel):
    overall_quality: str
    overall_detail: str
    negative_text: str
    cluster_comparison: str
    method_text: str
    score_overall: Optional[float] = None
    n_negative: Optional[int] = None
    pct_negative: Optional[float] = None
    n_evaluated: Optional[int] = None
