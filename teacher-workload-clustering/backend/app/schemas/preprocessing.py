"""
Pydantic schemas for preprocessing API.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel


# ─────────────────── Analysis ───────────────────────────────────

class AnalysisCreateRequest(BaseModel):
    dataset_id: int
    name: str
    description: Optional[str] = None


class AnalysisResponse(BaseModel):
    id: int
    dataset_id: int
    created_by: int
    name: str
    description: Optional[str]
    status: str
    created_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class DatasetBrief(BaseModel):
    id: int
    filename_original: str
    row_count: Optional[int]
    column_count: Optional[int]
    file_size_bytes: Optional[int]
    uploaded_at: Optional[datetime]
    uploaded_by: int
    uploader_username: Optional[str] = None
    notes: Optional[str]

    class Config:
        from_attributes = True


# ─────────────────── Steps ──────────────────────────────────────

class StepStatusResponse(BaseModel):
    id: int
    analysis_id: int
    step: str
    status: str
    summary: Optional[dict] = None
    result_file: Optional[str] = None
    rows_in: Optional[int] = None
    rows_out: Optional[int] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AnalysisDetailResponse(BaseModel):
    analysis: AnalysisResponse
    steps: list[StepStatusResponse]

    class Config:
        from_attributes = True


# ─────────────────── Step Request Bodies ────────────────────────

class CleanRequest(BaseModel):
    confirm_empty_jabatan: bool = False


# ─────────────────── Alias ──────────────────────────────────────

class AliasCreateRequest(BaseModel):
    alias: str
    canonical: str


class AliasResponse(BaseModel):
    id: int
    alias: str
    canonical: str
    is_active: bool
    created_by: Optional[int]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


# ─────────────────── Final Data ─────────────────────────────────

class ScatterPoint(BaseModel):
    x: Optional[float]
    y: Optional[float]
    label: Optional[str]


class FinalDataResponse(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    row_count: int
    scatter_data: list[dict[str, Any]]
    summary: dict[str, Any]


# ─────────────────── Step Preview ───────────────────────────────

class StepPreviewResponse(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    total_rows: int
    step: str
