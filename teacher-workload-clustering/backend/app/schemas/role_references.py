"""
Pydantic schemas for RoleReference endpoints.
"""
from pydantic import BaseModel, field_validator
from typing import Optional
from datetime import datetime

from app.services.equivalence_calculator import normalize_category_input, ROLE_CATEGORIES


class RoleReferenceCreate(BaseModel):
    nama_jabatan: str
    jam_ekuivalen: float
    kategori_jabatan: Optional[str] = None
    posisi_detail: Optional[str] = None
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

    @field_validator("kategori_jabatan")
    @classmethod
    def validate_category(cls, v: Optional[str]) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        norm = normalize_category_input(v)
        if not norm or norm not in ROLE_CATEGORIES:
            raise ValueError(
                f"Kategori jabatan tidak valid. Gunakan salah satu: {', '.join(ROLE_CATEGORIES)}"
            )
        return norm


class RoleReferenceUpdate(BaseModel):
    nama_jabatan: Optional[str] = None
    jam_ekuivalen: Optional[float] = None
    kategori_jabatan: Optional[str] = None
    posisi_detail: Optional[str] = None
    keterangan: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("jam_ekuivalen")
    @classmethod
    def hours_non_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("Jam ekuivalen tidak boleh negatif")
        return v

    @field_validator("kategori_jabatan")
    @classmethod
    def validate_category(cls, v: Optional[str]) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        norm = normalize_category_input(v)
        if not norm or norm not in ROLE_CATEGORIES:
            raise ValueError(
                f"Kategori jabatan tidak valid. Gunakan salah satu: {', '.join(ROLE_CATEGORIES)}"
            )
        return norm


class RoleReferenceResponse(BaseModel):
    id: int
    nama_jabatan: str
    jam_ekuivalen: float
    kategori_jabatan: Optional[str] = None
    posisi_detail: Optional[str] = None
    keterangan: Optional[str] = None
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class RoleReferenceImportPreview(BaseModel):
    nama_jabatan: str
    jam_ekuivalen: float
    kategori_jabatan: Optional[str] = None
    posisi_detail: Optional[str] = None
    keterangan: Optional[str] = None
    is_conflict: bool = False
    existing_jam: Optional[float] = None
