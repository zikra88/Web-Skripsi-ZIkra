"""
Pydantic schemas for Analysis endpoints.
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class AnalysisCreate(BaseModel):
    dataset_id: int
    name: str
    description: Optional[str] = None
    n_clusters: Optional[int] = 3
    max_iter: Optional[int] = 300
    random_state: Optional[int] = 42


class AnalysisResponse(BaseModel):
    id: int
    dataset_id: int
    created_by: int
    name: str
    description: Optional[str] = None
    status: str
    n_clusters: Optional[int] = None
    silhouette_score: Optional[float] = None
    result_path: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
