"""
Preprocessing API router.
All endpoints require admin role.
"""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Analysis,
    AnalysisPreprocessingStep,
    AnalysisStatusEnum,
    Dataset,
    PreprocessingStepEnum,
    RoleAlias,
    StepStatusEnum,
    User,
)
from app.api.deps import get_current_user, require_admin
from app.schemas.preprocessing import (
    AliasCreateRequest,
    AliasResponse,
    AnalysisCreateRequest,
    AnalysisDetailResponse,
    AnalysisResponse,
    CleanRequest,
    DatasetBrief,
    FinalDataResponse,
    StepPreviewResponse,
    StepStatusResponse,
)
from app.services import preprocessing as svc

router = APIRouter(prefix="/preprocessing", tags=["preprocessing"])

PREVIEW_LIMIT = 200


# ─────────────── helpers ───────────────────────────────────────

def _get_analysis_or_404(db: Session, analysis_id: int) -> Analysis:
    obj = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Analisis tidak ditemukan.")
    return obj


def _step_to_schema(step: AnalysisPreprocessingStep) -> StepStatusResponse:
    summary = None
    if step.summary_json:
        try:
            summary = json.loads(step.summary_json)
        except Exception:
            summary = None
    return StepStatusResponse(
        id=step.id,
        analysis_id=step.analysis_id,
        step=step.step.value if hasattr(step.step, "value") else str(step.step),
        status=step.status.value if hasattr(step.status, "value") else str(step.status),
        summary=summary,
        result_file=step.result_file,
        rows_in=step.rows_in,
        rows_out=step.rows_out,
        error_message=step.error_message,
        started_at=step.started_at,
        completed_at=step.completed_at,
        created_at=step.created_at,
    )


def _analysis_to_schema(analysis: Analysis) -> AnalysisResponse:
    return AnalysisResponse(
        id=analysis.id,
        dataset_id=analysis.dataset_id,
        created_by=analysis.created_by,
        name=analysis.name,
        description=analysis.description,
        status=analysis.status.value if hasattr(analysis.status, "value") else str(analysis.status),
        created_at=analysis.created_at,
        started_at=analysis.started_at,
        completed_at=analysis.completed_at,
    )


# ─────────────── datasets (list for picker) ────────────────────

@router.get("/datasets", response_model=list[DatasetBrief])
def list_datasets_for_preprocessing(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """List all uploaded datasets so admin can pick one for preprocessing."""
    datasets = db.query(Dataset).order_by(Dataset.uploaded_at.desc()).all()
    result = []
    for ds in datasets:
        uploader = db.query(User).filter(User.id == ds.uploaded_by).first()
        result.append(DatasetBrief(
            id=ds.id,
            filename_original=ds.filename_original,
            row_count=ds.row_count,
            column_count=ds.column_count,
            file_size_bytes=ds.file_size_bytes,
            uploaded_at=ds.uploaded_at,
            uploaded_by=ds.uploaded_by,
            uploader_username=uploader.username if uploader else None,
            notes=ds.notes,
        ))
    return result


# ─────────────── analyses CRUD ────────────────────────────────

@router.post("/analyses", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
def create_analysis(
    payload: AnalysisCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    dataset = db.query(Dataset).filter(Dataset.id == payload.dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset tidak ditemukan.")

    analysis = Analysis(
        dataset_id=payload.dataset_id,
        created_by=current_user.id,
        name=payload.name,
        description=payload.description,
        status=AnalysisStatusEnum.pending,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return _analysis_to_schema(analysis)


@router.get("/analyses", response_model=list[AnalysisResponse])
def list_analyses(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    analyses = db.query(Analysis).order_by(Analysis.created_at.desc()).all()
    return [_analysis_to_schema(a) for a in analyses]


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetailResponse)
def get_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    analysis = _get_analysis_or_404(db, analysis_id)
    steps = (
        db.query(AnalysisPreprocessingStep)
        .filter_by(analysis_id=analysis_id)
        .all()
    )
    return AnalysisDetailResponse(
        analysis=_analysis_to_schema(analysis),
        steps=[_step_to_schema(s) for s in steps],
    )


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    analysis = _get_analysis_or_404(db, analysis_id)
    import shutil
    from app.core.config import BASE_DIR
    from app.models import UserAnalysisAccess, ClusteringRun, SilhouetteEvaluation
    db.query(UserAnalysisAccess).filter_by(analysis_id=analysis_id).delete()
    for cr in db.query(ClusteringRun).filter_by(analysis_id=analysis_id).all():
        for ev in db.query(SilhouetteEvaluation).filter_by(clustering_run_id=cr.id).all():
            if ev.result_path and Path(ev.result_path).exists():
                shutil.rmtree(ev.result_path, ignore_errors=True)
            db.delete(ev)
        if cr.result_path and Path(cr.result_path).exists():
            shutil.rmtree(cr.result_path, ignore_errors=True)
        db.delete(cr)
    db.delete(analysis)
    db.commit()
    proc_dir = Path(BASE_DIR) / "processed" / str(analysis_id)
    if proc_dir.exists():
        shutil.rmtree(proc_dir, ignore_errors=True)


@router.get("/analyses/{analysis_id}/steps", response_model=list[StepStatusResponse])
def get_steps(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    steps = (
        db.query(AnalysisPreprocessingStep)
        .filter_by(analysis_id=analysis_id)
        .all()
    )
    return [_step_to_schema(s) for s in steps]


# ─────────────── step runners ─────────────────────────────────

@router.post("/analyses/{analysis_id}/validate")
def run_validate(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_validate(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/clean")
def run_clean(
    analysis_id: int,
    payload: CleanRequest = CleanRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_clean(db, analysis_id, confirm_empty_jabatan=payload.confirm_empty_jabatan)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/normalize")
def run_normalize(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_normalize(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/equivalence")
def run_equivalence(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_equivalence(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/outliers")
def run_outlier(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_outlier(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/transform")
def run_transform(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_transform(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyses/{analysis_id}/standardize")
def run_standardize(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        summary = svc.run_standardize(db, analysis_id)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ─────────────── final data & export ──────────────────────────

@router.get("/analyses/{analysis_id}/final-data", response_model=FinalDataResponse)
def get_final_data(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        result = svc.get_final_data(db, analysis_id)
        return FinalDataResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/analyses/{analysis_id}/export")
def export_excel(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        wb_bytes = svc.build_export_excel(db, analysis_id)
        return StreamingResponse(
            BytesIO(wb_bytes),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=preprocessing_analysis_{analysis_id}.xlsx"
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/analyses/{analysis_id}/export-csv")
def export_csv(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        # Find final.csv
        from app.core.config import BASE_DIR
        final_path = Path(BASE_DIR) / "processed" / str(analysis_id) / "final.csv"
        if not final_path.exists():
            raise ValueError("Dataset final belum tersedia. Jalankan semua langkah terlebih dahulu.")
        content = final_path.read_bytes()
        return StreamingResponse(
            BytesIO(content),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=final_dataset_{analysis_id}.csv"
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/analyses/{analysis_id}/step-data/{step}", response_model=StepPreviewResponse)
def get_step_data(
    analysis_id: int,
    step: str,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _get_analysis_or_404(db, analysis_id)
    try:
        result = svc.get_step_preview(db, analysis_id, step, limit=limit)
        return StepPreviewResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ─────────────── role aliases ─────────────────────────────────

@router.get("/role-aliases", response_model=list[AliasResponse])
def list_aliases(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    aliases = db.query(RoleAlias).order_by(RoleAlias.created_at.desc()).all()
    return [
        AliasResponse(
            id=a.id,
            alias=a.alias,
            canonical=a.canonical,
            is_active=a.is_active,
            created_by=a.created_by,
            created_at=a.created_at,
        )
        for a in aliases
    ]


@router.post("/role-aliases", response_model=AliasResponse, status_code=status.HTTP_201_CREATED)
def create_alias(
    payload: AliasCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    alias_lower = payload.alias.strip().lower()
    existing = db.query(RoleAlias).filter(RoleAlias.alias == alias_lower).first()
    if existing:
        # Update canonical if already exists
        existing.canonical = payload.canonical.strip()
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return AliasResponse(
            id=existing.id,
            alias=existing.alias,
            canonical=existing.canonical,
            is_active=existing.is_active,
            created_by=existing.created_by,
            created_at=existing.created_at,
        )

    alias_obj = RoleAlias(
        alias=alias_lower,
        canonical=payload.canonical.strip(),
        is_active=True,
        created_by=current_user.id,
    )
    db.add(alias_obj)
    db.commit()
    db.refresh(alias_obj)
    return AliasResponse(
        id=alias_obj.id,
        alias=alias_obj.alias,
        canonical=alias_obj.canonical,
        is_active=alias_obj.is_active,
        created_by=alias_obj.created_by,
        created_at=alias_obj.created_at,
    )


@router.delete("/role-aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alias(
    alias_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    alias_obj = db.query(RoleAlias).filter(RoleAlias.id == alias_id).first()
    if not alias_obj:
        raise HTTPException(status_code=404, detail="Alias tidak ditemukan.")
    alias_obj.is_active = False
    db.commit()
