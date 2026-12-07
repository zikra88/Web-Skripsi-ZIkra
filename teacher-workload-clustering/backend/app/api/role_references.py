"""
Role References router — full CRUD + bulk import from Excel + template download.
Admin-only for write operations.
"""
import io
from typing import Optional, List

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import RoleReference, Analysis, User
from app.schemas.role_references import (
    RoleReferenceCreate,
    RoleReferenceUpdate,
    RoleReferenceResponse,
    RoleReferenceImportPreview,
)
from app.api.deps import get_current_user, require_admin
from app.services.equivalence_calculator import (
    classify_role_reference_category,
    normalize_category_input,
)

router = APIRouter(prefix="/role-references", tags=["role-references"])

REQUIRED_IMPORT_COLS = ["Nama Jabatan", "Jam Ekuivalen"]


def _normalize(col: str) -> str:
    return col.strip().lower()


# ─── List / Get ─────────────────────────────────────────────────────────────

@router.get("/", response_model=list[RoleReferenceResponse])
def list_role_references(
    include_inactive: bool = False,
    kategori: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(RoleReference)
    if not include_inactive:
        q = q.filter(RoleReference.is_active == True)
    if kategori == "unclassified":
        q = q.filter(RoleReference.kategori_jabatan.is_(None))
    elif kategori:
        norm_kat = normalize_category_input(kategori)
        if norm_kat:
            q = q.filter(RoleReference.kategori_jabatan == norm_kat)
    return q.order_by(RoleReference.nama_jabatan).all()


@router.get("/template")
def download_template(_: User = Depends(require_admin)):
    """Download empty Excel template for role references."""
    df = pd.DataFrame(columns=["Nama Jabatan", "Jam Ekuivalen", "Kategori Jabatan", "Posisi Detail", "Keterangan"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Referensi Jabatan")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=template_konversi_jabatan.xlsx"},
    )


# ─── Preview import ─────────────────────────────────────────────────────────

@router.post("/import-preview", status_code=200)
def preview_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Parse and validate an Excel file for role reference import.
    Returns valid rows, invalid rows, and conflict info.
    Does NOT write to database yet.
    """
    suffix = file.filename and file.filename.lower().rsplit(".", 1)[-1]
    if suffix not in ("xlsx", "xls"):
        raise HTTPException(422, "Format tidak didukung. Gunakan .xlsx atau .xls")

    content = file.file.read()
    if not content:
        raise HTTPException(422, "File kosong.")

    try:
        engine = "xlrd" if suffix == "xls" else "openpyxl"
        df = pd.read_excel(io.BytesIO(content), engine=engine)
    except Exception as e:
        raise HTTPException(422, f"Tidak dapat membaca file: {e}")

    # Normalize columns
    col_norm_map = {_normalize(c): c for c in df.columns}
    req_norm = [_normalize(r) for r in REQUIRED_IMPORT_COLS]
    missing = [REQUIRED_IMPORT_COLS[i] for i, rn in enumerate(req_norm) if rn not in col_norm_map]
    if missing:
        raise HTTPException(422, f"Kolom wajib tidak ditemukan: {', '.join(missing)}")

    col_jabatan = col_norm_map[_normalize("Nama Jabatan")]
    col_jam = col_norm_map[_normalize("Jam Ekuivalen")]
    col_kat = col_norm_map.get(_normalize("Kategori Jabatan"))
    col_pos = col_norm_map.get(_normalize("Posisi Detail"))
    col_ket = col_norm_map.get(_normalize("Keterangan"))

    # Existing jabatan in DB (for conflict detection)
    existing = {
        r.nama_jabatan.strip().lower(): r
        for r in db.query(RoleReference).all()
    }

    valid_rows = []
    invalid_rows = []
    conflict_rows = []

    for idx, row in df.iterrows():
        row_num = idx + 2  # 1-based, +1 for header
        nama = str(row[col_jabatan]).strip() if pd.notna(row[col_jabatan]) else ""
        jam_raw = row[col_jam]
        ket = str(row[col_ket]).strip() if col_ket and pd.notna(row[col_ket]) else ""
        pos = str(row[col_pos]).strip() if col_pos and pd.notna(row[col_pos]) else ""
        kat_raw = row[col_kat] if col_kat and pd.notna(row[col_kat]) else None

        errors = []
        if not nama:
            errors.append("Nama Jabatan kosong")
        if pd.isna(jam_raw):
            errors.append("Jam Ekuivalen kosong")
        else:
            try:
                jam = float(jam_raw)
                if jam < 0:
                    errors.append("Jam Ekuivalen tidak boleh negatif")
            except (ValueError, TypeError):
                errors.append(f"Jam Ekuivalen bukan angka: {jam_raw!r}")
                jam = None

        kat_val = None
        if kat_raw is not None and str(kat_raw).strip() != "":
            kat_val = normalize_category_input(kat_raw)
            if kat_val is None:
                errors.append(f"Kategori Jabatan tidak dikenal: {kat_raw!r}")

        if errors:
            invalid_rows.append({
                "row": row_num,
                "nama_jabatan": nama or "(kosong)",
                "jam_ekuivalen": str(jam_raw),
                "kategori_jabatan": str(kat_raw) if kat_raw is not None else None,
                "keterangan": ket,
                "errors": errors,
            })
            continue

        jam = float(jam_raw)
        if kat_val is None:
            kat_val = classify_role_reference_category(nama, jam)
        is_conflict = nama.lower() in existing
        entry = {
            "row": row_num,
            "nama_jabatan": nama,
            "jam_ekuivalen": jam,
            "kategori_jabatan": kat_val,
            "posisi_detail": pos or None,
            "keterangan": ket or None,
            "is_conflict": is_conflict,
            "existing_jam": existing[nama.lower()].jam_ekuivalen if is_conflict else None,
        }
        valid_rows.append(entry)
        if is_conflict:
            conflict_rows.append(entry)

    return {
        "total_rows": len(df),
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "conflict_count": len(conflict_rows),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
    }


@router.post("/import-confirm", status_code=200)
def confirm_import(
    payload: dict,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Commit validated rows to database.
    payload: { rows: [{nama_jabatan, jam_ekuivalen, keterangan, overwrite_conflict}], skip_conflicts: bool }
    """
    rows = payload.get("rows", [])
    skip_conflicts = payload.get("skip_conflicts", True)

    inserted = 0
    updated = 0
    skipped = 0
    errors = []

    for row in rows:
        nama = str(row.get("nama_jabatan", "")).strip()
        jam = row.get("jam_ekuivalen")
        ket = row.get("keterangan") or None
        pos = row.get("posisi_detail") or None
        kat_in = row.get("kategori_jabatan")
        kat = normalize_category_input(kat_in) if kat_in else classify_role_reference_category(nama, float(jam) if jam is not None else None)
        overwrite = row.get("overwrite_conflict", not skip_conflicts)

        if not nama or jam is None:
            errors.append(f"Data tidak valid: {row}")
            continue

        try:
            jam = float(jam)
        except (ValueError, TypeError):
            errors.append(f"Jam ekuivalen tidak valid untuk '{nama}'")
            continue

        existing = db.query(RoleReference).filter(
            RoleReference.nama_jabatan.ilike(nama)
        ).first()

        if existing:
            if overwrite:
                existing.jam_ekuivalen = jam
                existing.kategori_jabatan = kat
                existing.posisi_detail = pos
                existing.keterangan = ket
                existing.is_active = True
                db.commit()
                updated += 1
            else:
                skipped += 1
        else:
            ref = RoleReference(
                nama_jabatan=nama,
                jam_ekuivalen=jam,
                kategori_jabatan=kat,
                posisi_detail=pos,
                keterangan=ket,
                is_active=True,
            )
            db.add(ref)
            db.commit()
            inserted += 1

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": errors,
        "message": f"Import selesai: {inserted} ditambahkan, {updated} diperbarui, {skipped} dilewati.",
    }


# ─── Single CRUD ─────────────────────────────────────────────────────────────

@router.post("/", response_model=RoleReferenceResponse, status_code=201)
def create_role_reference(
    payload: RoleReferenceCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    existing = db.query(RoleReference).filter(
        RoleReference.nama_jabatan.ilike(payload.nama_jabatan.strip())
    ).first()
    if existing:
        raise HTTPException(409, "Nama jabatan sudah terdaftar")

    kat = payload.kategori_jabatan
    if kat is None:
        kat = classify_role_reference_category(payload.nama_jabatan, payload.jam_ekuivalen)

    ref = RoleReference(
        nama_jabatan=payload.nama_jabatan.strip(),
        jam_ekuivalen=payload.jam_ekuivalen,
        kategori_jabatan=kat,
        posisi_detail=payload.posisi_detail.strip() if payload.posisi_detail else None,
        keterangan=payload.keterangan,
        is_active=True,
    )
    db.add(ref)
    db.commit()
    db.refresh(ref)
    return ref


@router.get("/{ref_id}", response_model=RoleReferenceResponse)
def get_role_reference(
    ref_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ref = db.query(RoleReference).filter(RoleReference.id == ref_id).first()
    if not ref:
        raise HTTPException(404, "Data referensi tidak ditemukan")
    return ref


@router.patch("/{ref_id}", response_model=RoleReferenceResponse)
def update_role_reference(
    ref_id: int,
    payload: RoleReferenceUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    ref = db.query(RoleReference).filter(RoleReference.id == ref_id).first()
    if not ref:
        raise HTTPException(404, "Data referensi tidak ditemukan")

    updates = payload.model_dump(exclude_unset=True)
    if "nama_jabatan" in updates:
        new_name = updates["nama_jabatan"].strip()
        dup = db.query(RoleReference).filter(
            RoleReference.nama_jabatan.ilike(new_name),
            RoleReference.id != ref_id,
        ).first()
        if dup:
            raise HTTPException(409, "Nama jabatan sudah terdaftar")
        updates["nama_jabatan"] = new_name

    for field, value in updates.items():
        setattr(ref, field, value)

    db.commit()
    db.refresh(ref)
    return ref


@router.delete("/{ref_id}", status_code=204)
def delete_role_reference(
    ref_id: int,
    force: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    ref = db.query(RoleReference).filter(RoleReference.id == ref_id).first()
    if not ref:
        raise HTTPException(404, "Data referensi tidak ditemukan")

    # Check if used in any analysis (via soft-delete safety)
    # For now we soft-delete by default; hard delete only if force=True and no dependency
    if force:
        db.delete(ref)
        db.commit()
    else:
        ref.is_active = False
        db.commit()


class BulkDeleteRoleReferencesRequest(BaseModel):
    ids: list[int]
    force: bool = False


@router.post("/bulk-delete")
def bulk_delete_role_references(
    body: BulkDeleteRoleReferencesRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Bulk soft-delete (deactivate) or hard-delete role references (Admin only)."""
    if not body.ids:
        raise HTTPException(400, "Pilih minimal satu jabatan")

    refs = db.query(RoleReference).filter(RoleReference.id.in_(body.ids)).all()
    if not refs:
        raise HTTPException(404, "Data referensi tidak ditemukan")

    for ref in refs:
        if body.force:
            db.delete(ref)
        else:
            ref.is_active = False
    db.commit()
    return {"affected": len(refs), "force": body.force}
