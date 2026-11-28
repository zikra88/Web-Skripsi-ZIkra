"""
Pydantic schemas for RoleReference endpoints.
"""
from pydantic import BaseModel, field_validator
from typing import Optional
from datetime import datetime


class RoleReferenceCreate(BaseModel):
    nama_jabatan: str
    jam_ekuivalen: float
    keterangan: Optional[str] = None

    @field_validator("nama_jabatan")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Nama jabatan tidak boleh kosong")
        return v

    @field_validator("jam_ekuivalen")
    @classmethod
    def hours_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError("Jam ekuivalen tidak boleh negatif")
        return v


class RoleReferenceUpdate(BaseModel):
    nama_jabatan: Optional[str] = None
    jam_ekuivalen: Optional[float] = None
    keterangan: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("jam_ekuivalen")
    @classmethod
    def hours_non_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("Jam ekuivalen tidak boleh negatif")
        return v


class RoleReferenceResponse(BaseModel):
    id: int
    nama_jabatan: str
    jam_ekuivalen: float
    keterangan: Optional[str] = None
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class RoleReferenceImportPreview(BaseModel):
    nama_jabatan: str
    jam_ekuivalen: float
    keterangan: Optional[str] = None
    is_conflict: bool = False
    existing_jam: Optional[float] = None
