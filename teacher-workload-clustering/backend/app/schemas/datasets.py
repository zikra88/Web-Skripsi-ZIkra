"""
Pydantic schemas for Dataset endpoints.
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class DatasetResponse(BaseModel):
    id: int
    filename_original: str
    filename_internal: str
    row_count: Optional[int] = None
    column_count: Optional[int] = None
    file_size_bytes: Optional[int] = None
    uploaded_at: Optional[datetime] = None
    uploaded_by: int
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class DatasetListResponse(BaseModel):
    items: list[DatasetResponse]
    total: int
