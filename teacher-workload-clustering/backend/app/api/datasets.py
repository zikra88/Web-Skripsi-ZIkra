"""
Datasets router — full CRUD + preview + validate.
Admin-only for write operations.
"""
import uuid
import json
import shutil
from pathlib import Path
from typing import Optional, List

import pandas as pd
from fastapi import (
    APIRouter, Depends, HTTPException, UploadFile, File,
    Form, status, Query,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.models import Dataset, Analysis, User
from app.schemas.datasets import DatasetResponse, DatasetListResponse, DatasetDetailResponse
from app.api.deps import get_current_user, require_admin

router = APIRouter(prefix="/datasets", tags=["datasets"])

ALLOWED_EXTENSIONS = {".xlsx", ".xls"}

# Required columns for the research dataset (case-insensitive strip)
REQUIRED_COLUMNS = [
    "Nama Guru SMA",
    "Nama Sekolah SMA",
    "Jumlah Jam Mengajar/Minggu",
    "Jabatan Tambahan",
]


# ─── Helpers ────────────────────────────────────────────────────────────────

def _normalize_col(col: str) -> str:
    return col.strip().lower()


def _read_excel_safe(file_path: Path, sheet_name=0) -> pd.DataFrame:
    """Read Excel with appropriate engine. Raises ValueError on failure."""
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".xls":
            df = pd.read_excel(file_path, sheet_name=sheet_name, engine="xlrd")
        else:
            df = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")
        return df
    except Exception as e:
        raise ValueError(f"Tidak dapat membaca file Excel: {str(e)}")


def _get_sheet_names(file_path: Path) -> list[str]:
    """Return list of sheet names from an Excel file."""
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".xls":
            import xlrd
            wb = xlrd.open_workbook(str(file_path))
            return wb.sheet_names()
        else:
            import openpyxl
            wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
            names = wb.sheetnames
            wb.close()
            return names
    except Exception as e:
        raise ValueError(f"Tidak dapat membaca worksheet: {str(e)}")


def _validate_dataframe(df: pd.DataFrame) -> dict:
    """
    Validate dataframe columns and produce validation summary.
    Does NOT modify data.
    Returns dict with found_required, missing_required, extra_columns, warnings.
    """
    if df.empty:
        raise ValueError("Dataset kosong atau tidak memiliki baris data.")

    # Normalize columns for matching
    col_map = {_normalize_col(c): c for c in df.columns}
    req_norm = [_normalize_col(r) for r in REQUIRED_COLUMNS]

    found_required = [REQUIRED_COLUMNS[i] for i, rn in enumerate(req_norm) if rn in col_map]
    missing_required = [REQUIRED_COLUMNS[i] for i, rn in enumerate(req_norm) if rn not in col_map]

    extra_cols = [c for cn, c in col_map.items() if cn not in req_norm]

    # Count missing values per required column
    null_counts = {}
    for req_col in found_required:
        norm = _normalize_col(req_col)
        actual_col = col_map[norm]
        count = int(df[actual_col].isna().sum())
        null_counts[req_col] = count

    total_nulls = int(df.isnull().sum().sum())

    # Rows with any missing value in required columns
    req_actual_cols = [col_map[_normalize_col(r)] for r in found_required if _normalize_col(r) in col_map]
    rows_with_missing = int(df[req_actual_cols].isnull().any(axis=1).sum()) if req_actual_cols else 0

    # Check for duplicate column names in original
    has_duplicate_cols = len(df.columns) != len(set(df.columns))

    warnings = []
    if missing_required:
        warnings.append(f"Kolom wajib tidak ditemukan: {', '.join(missing_required)}")
    if has_duplicate_cols:
        warnings.append("Ditemukan nama kolom yang duplikat.")
    for col_name, cnt in null_counts.items():
        if cnt > 0:
            warnings.append(f"Kolom '{col_name}' memiliki {cnt} nilai kosong.")

    return {
        "found_required": found_required,
        "missing_required": missing_required,
        "extra_columns": extra_cols,
        "total_nulls": total_nulls,
        "rows_with_missing": rows_with_missing,
        "null_counts_per_column": null_counts,
        "warnings": warnings,
        "has_duplicate_cols": has_duplicate_cols,
    }


# ─── Routes ─────────────────────────────────────────────────────────────────

@router.get("/", response_model=DatasetListResponse)
def list_datasets(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """List all datasets with analysis count."""
    datasets = db.query(Dataset).order_by(Dataset.uploaded_at.desc()).all()
    items = []
    for ds in datasets:
        analysis_count = db.query(Analysis).filter(Analysis.dataset_id == ds.id).count()
        items.append({
            **DatasetResponse.model_validate(ds).model_dump(),
            "analysis_count": analysis_count,
            "uploader_username": ds.uploader.username if ds.uploader else None,
        })
    return {"items": items, "total": len(items)}


@router.post("/validate", status_code=200)
def validate_dataset(
    file: UploadFile = File(...),
    sheet_name: Optional[str] = Form(default=None),
    _: User = Depends(require_admin),
):
    """
    Validate uploaded Excel file WITHOUT saving permanently.
    Returns: sheet_names, validation summary, column info, row/col counts.
    Saves a temp file for preview (temp_path stored in response for subsequent /upload).
    """
    if not file.filename:
        raise HTTPException(422, "Filename is required")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(422, f"Format tidak didukung. Gunakan .xlsx atau .xls")

    # Save to temp location for validation
    tmp_name = f"tmp_{uuid.uuid4().hex}{suffix}"
    tmp_path = settings.upload_path / tmp_name
    try:
        with tmp_path.open("wb") as buf:
            shutil.copyfileobj(file.file, buf)
    except Exception as e:
        raise HTTPException(500, f"Gagal menyimpan file sementara: {e}")

    file_size = tmp_path.stat().st_size
    if file_size == 0:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, "File kosong, tidak dapat diproses.")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_bytes:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(413, f"Ukuran file melebihi batas {settings.MAX_UPLOAD_SIZE_MB} MB.")

    # Get sheet names
    try:
        sheet_names = _get_sheet_names(tmp_path)
    except ValueError as e:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))

    if not sheet_names:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, "Tidak ditemukan worksheet di dalam file.")

    # Determine which sheet to read
    selected_sheet = sheet_name if sheet_name and sheet_name in sheet_names else sheet_names[0]

    # Read the sheet
    try:
        df = _read_excel_safe(tmp_path, sheet_name=selected_sheet)
    except ValueError as e:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))

    if len(df.columns) == 0:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, "Sheet tidak memiliki kolom (header).")

    # Validate
    try:
        validation = _validate_dataframe(df)
    except ValueError as e:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))

    # Return validation result + temp file token for saving later
    return {
        "tmp_filename": tmp_name,
        "original_filename": file.filename,
        "file_size_bytes": file_size,
        "sheet_names": sheet_names,
        "selected_sheet": selected_sheet,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": list(df.columns),
        "validation": validation,
        "is_valid": len(validation["missing_required"]) == 0,
    }


@router.post("/validate-sheet", status_code=200)
def validate_sheet(
    tmp_filename: str = Form(...),
    sheet_name: str = Form(...),
    _: User = Depends(require_admin),
):
    """Re-validate using a different sheet on an already-uploaded temp file."""
    tmp_path = settings.upload_path / tmp_filename
    if not tmp_path.exists() or not tmp_filename.startswith("tmp_"):
        raise HTTPException(404, "File sementara tidak ditemukan.")

    try:
        sheet_names = _get_sheet_names(tmp_path)
    except ValueError as e:
        raise HTTPException(422, str(e))

    if sheet_name not in sheet_names:
        raise HTTPException(422, f"Sheet '{sheet_name}' tidak ditemukan.")

    try:
        df = _read_excel_safe(tmp_path, sheet_name=sheet_name)
    except ValueError as e:
        raise HTTPException(422, str(e))

    try:
        validation = _validate_dataframe(df)
    except ValueError as e:
        raise HTTPException(422, str(e))

    return {
        "selected_sheet": sheet_name,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": list(df.columns),
        "validation": validation,
        "is_valid": len(validation["missing_required"]) == 0,
    }


@router.post("/save", response_model=DatasetDetailResponse, status_code=201)
def save_dataset(
    tmp_filename: str = Form(...),
    original_filename: str = Form(...),
    sheet_name: str = Form(...),
    row_count: int = Form(...),
    column_count: int = Form(...),
    notes: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Persist a previously validated temp file as an official dataset record.
    Renames the temp file to a permanent internal name.
    """
    tmp_path = settings.upload_path / tmp_filename
    if not tmp_path.exists() or not tmp_filename.startswith("tmp_"):
        raise HTTPException(404, "File sementara tidak ditemukan atau sudah kedaluwarsa.")

    suffix = tmp_path.suffix.lower()
    permanent_name = f"{uuid.uuid4().hex}{suffix}"
    permanent_path = settings.upload_path / permanent_name

    try:
        shutil.move(str(tmp_path), str(permanent_path))
    except Exception as e:
        raise HTTPException(500, f"Gagal menyimpan file: {e}")

    file_size = permanent_path.stat().st_size

    # Build notes with sheet info
    sheet_meta = json.dumps({"sheet_name": sheet_name})
    combined_notes = sheet_meta if not notes else f"{sheet_meta}|{notes}"

    dataset = Dataset(
        filename_original=original_filename,
        filename_internal=permanent_name,
        file_path=str(permanent_path),
        row_count=row_count,
        column_count=column_count,
        file_size_bytes=file_size,
        uploaded_by=current_user.id,
        notes=combined_notes,
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

    analysis_count = db.query(Analysis).filter(Analysis.dataset_id == dataset.id).count()
    return {
        **DatasetResponse.model_validate(dataset).model_dump(),
        "analysis_count": analysis_count,
        "uploader_username": current_user.username,
        "sheet_name": sheet_name,
    }


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(404, "Dataset tidak ditemukan")
    analysis_count = db.query(Analysis).filter(Analysis.dataset_id == dataset_id).count()
    sheet_name = None
    if dataset.notes:
        try:
            meta_part = dataset.notes.split("|")[0]
            meta = json.loads(meta_part)
            sheet_name = meta.get("sheet_name")
        except Exception:
            pass
    return {
        **DatasetResponse.model_validate(dataset).model_dump(),
        "analysis_count": analysis_count,
        "uploader_username": dataset.uploader.username if dataset.uploader else None,
        "sheet_name": sheet_name,
    }


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Return all rows from the dataset file as JSON for frontend preview."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(404, "Dataset tidak ditemukan")

    file_path = Path(dataset.file_path)
    if not file_path.exists():
        raise HTTPException(404, "File dataset tidak ditemukan di server")

    # Determine sheet
    sheet_name = 0
    if dataset.notes:
        try:
            meta_part = dataset.notes.split("|")[0]
            meta = json.loads(meta_part)
            if "sheet_name" in meta:
                sheet_name = meta["sheet_name"]
        except Exception:
            pass

    try:
        df = _read_excel_safe(file_path, sheet_name=sheet_name)
    except ValueError as e:
        raise HTTPException(500, str(e))

    # Replace NaN with None for JSON serialization
    df = df.where(pd.notna(df), other=None)
    # Convert all values to JSON-safe types (handles Timestamps, numpy types, etc.)
    rows_raw = df.to_dict(orient="records")
    rows = []
    for row in rows_raw:
        clean_row = {}
        for k, v in row.items():
            if v is None:
                clean_row[k] = None
            elif hasattr(v, 'item'):
                # numpy scalar → python scalar
                clean_row[k] = v.item()
            elif hasattr(v, 'isoformat'):
                # datetime / Timestamp
                clean_row[k] = v.isoformat()
            else:
                try:
                    import json as _json
                    _json.dumps(v)
                    clean_row[k] = v
                except (TypeError, ValueError):
                    clean_row[k] = str(v)
        rows.append(clean_row)

    return {
        "dataset_id": dataset_id,
        "filename": dataset.filename_original,
        "sheet_name": sheet_name,
        "columns": list(df.columns),
        "row_count": len(rows),
        "rows": rows,
    }


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(404, "Dataset tidak ditemukan")
    has_analyses = db.query(Analysis).filter(Analysis.dataset_id == dataset_id).first()
    if has_analyses:
        raise HTTPException(409, "Dataset tidak dapat dihapus karena memiliki riwayat analisis.")
    file_path = Path(dataset.file_path)
    if file_path.exists():
        file_path.unlink()
    db.delete(dataset)
    db.commit()
