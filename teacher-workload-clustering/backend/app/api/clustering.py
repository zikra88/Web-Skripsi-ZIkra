"""
K-Means Clustering API endpoints.
"""
from __future__ import annotations

import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.core.config import BASE_DIR
from app.core.database import SessionLocal, get_db
from app.models import (
    Analysis,
    AnalysisPreprocessingStep,
    AnalysisStatusEnum,
    ClusterCentroid,
    ClusteringRun,
    ClusteringStatusEnum,
    PreprocessingStepEnum,
    RoleEnum,
    StepStatusEnum,
    User,
    UserAnalysisAccess,
)
from app.schemas.clustering import (
    AccessGrantRequest,
    AvailableAnalysis,
    ClusteringRunListItem,
    ClusteringRunResponse,
)
from app.services import clustering as svc

router = APIRouter(prefix="/clustering", tags=["clustering"])


def _can_access_run(user: User, run: ClusteringRun, db: Session) -> bool:
    """Admin bypasses; regular user needs UserAnalysisAccess for the linked analysis."""
    if user.role == RoleEnum.admin:
        return True
    access = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == user.id,
            UserAnalysisAccess.analysis_id == run.analysis_id,
        )
        .first()
    )
    return access is not None


def _get_run_with_access(run_id: int, db: Session, current_user: User, require_completed: bool = True) -> ClusteringRun:
    run = db.query(ClusteringRun).filter(ClusteringRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Clustering run tidak ditemukan")
    if not _can_access_run(current_user, run, db):
        raise HTTPException(status_code=403, detail="Akses ditolak")
    if require_completed and run.status != ClusteringStatusEnum.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Clustering run belum selesai (status={run.status.value if run.status else 'unknown'})",
        )
    return run


def _run_clustering_background(run_id: int):
    """Execute clustering in a background thread with its own DB session."""
    db = SessionLocal()
    try:
        run = db.query(ClusteringRun).filter(ClusteringRun.id == run_id).first()
        if not run:
            return
        svc.execute_clustering_for_run(db, run)
    except Exception:
        # Failure status and error_message already recorded by execute_clustering_for_run
        pass
    finally:
        db.close()


# ─────────────────────── available analyses ──────────────────────

@router.get("/available-analyses", response_model=list[AvailableAnalysis])
def list_available_analyses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return preprocessing analyses that are completed and ready for clustering.
    Admin sees all; regular users see only analyses they have access to.
    """
    q = db.query(Analysis).filter(Analysis.status == AnalysisStatusEnum.completed)

    if current_user.role != RoleEnum.admin:
        access_ids = (
            db.query(UserAnalysisAccess.analysis_id)
            .filter(UserAnalysisAccess.user_id == current_user.id)
            .all()
        )
        ids = [a[0] for a in access_ids]
        q = q.filter(Analysis.id.in_(ids))

    analyses = q.order_by(Analysis.created_at.desc()).all()

    result: list[AvailableAnalysis] = []
    for a in analyses:
        existing_run = (
            db.query(ClusteringRun)
            .filter(ClusteringRun.analysis_id == a.id)
            .order_by(ClusteringRun.created_at.desc(), ClusteringRun.id.desc())
            .first()
        )
        std_step = (
            db.query(AnalysisPreprocessingStep)
            .filter(
                AnalysisPreprocessingStep.analysis_id == a.id,
                AnalysisPreprocessingStep.step == PreprocessingStepEnum.standardize,
                AnalysisPreprocessingStep.status == StepStatusEnum.completed,
            )
            .first()
        )
        total_rows = std_step.rows_out if std_step else None

        # Verify z-score columns exist in final.csv
        final_path = BASE_DIR / "processed" / str(a.id) / "final.csv"
        has_z = False
        if final_path.exists():
            try:
                cols = pd.read_csv(final_path, nrows=0).columns.tolist()
                has_z = "z_jam_mengajar" in cols and "z_jam_ekuivalen" in cols
            except Exception:
                has_z = False

        result.append(AvailableAnalysis(
            id=a.id,
            name=a.name,
            dataset_name=a.dataset.filename_original if a.dataset else None,
            status=a.status.value if hasattr(a.status, "value") else str(a.status),
            created_at=a.created_at,
            completed_at=a.completed_at,
            total_rows=total_rows,
            has_z_columns=has_z,
            has_clustering=existing_run is not None,
            clustering_run_id=existing_run.id if existing_run else None,
        ))

    return result


# ─────────────────────── run clustering ─────────────────────────

@router.post("/analyses/{analysis_id}/run", status_code=status.HTTP_201_CREATED)
def run_clustering(
    analysis_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Start K-Means clustering (K=3, fixed config) for a completed preprocessing analysis. Admin only."""
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analisis tidak ditemukan")
    if analysis.status != AnalysisStatusEnum.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Preprocessing analisis belum selesai (status={analysis.status.value})",
        )

    # Verify final dataset exists before spawning run
    try:
        svc._load_final_data(analysis_id)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    run = ClusteringRun(
        analysis_id=analysis_id,
        created_by=admin.id,
        n_clusters=3,
        init_method="k-means++",
        n_init_trials=10,
        max_iter=300,
        tol=0.0001,
        random_state_base=42,
        status=ClusteringStatusEnum.running,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    run_id = run.id

    t = threading.Thread(
        target=_run_clustering_background,
        args=(run_id,),
        daemon=True,
    )
    t.start()

    return {
        "message": "Clustering dimulai",
        "run_id": run_id,
        "status": "running",
    }


# ─────────────────────── list & get runs ────────────────────────

@router.get("/runs", response_model=list[ClusteringRunListItem])
def list_runs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List clustering runs. Admin sees all; regular users see only granted analyses."""
    q = db.query(ClusteringRun)

    if current_user.role != RoleEnum.admin:
        access_ids = (
            db.query(UserAnalysisAccess.analysis_id)
            .filter(UserAnalysisAccess.user_id == current_user.id)
            .all()
        )
        ids = [a[0] for a in access_ids]
        q = q.filter(ClusteringRun.analysis_id.in_(ids))

    runs = q.order_by(ClusteringRun.created_at.desc(), ClusteringRun.id.desc()).all()

    result: list[ClusteringRunListItem] = []
    for run in runs:
        analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first()
        creator = db.query(User).filter(User.id == run.created_by).first()
        result.append(ClusteringRunListItem(
            id=run.id,
            analysis_id=run.analysis_id,
            analysis_name=analysis.name if analysis else None,
            dataset_name=analysis.dataset.filename_original if analysis and analysis.dataset else None,
            status=run.status.value if run.status else "unknown",
            best_inertia=run.best_inertia,
            n_iterations=run.n_iterations,
            total_data=run.total_data,
            created_by_username=creator.username if creator else None,
            created_at=run.created_at,
            completed_at=run.completed_at,
        ))
    return result


@router.get("/runs/{run_id}", response_model=ClusteringRunResponse)
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user, require_completed=False)
    return ClusteringRunResponse(
        id=run.id,
        analysis_id=run.analysis_id,
        created_by=run.created_by,
        status=run.status.value if run.status else "unknown",
        n_clusters=run.n_clusters,
        init_method=run.init_method,
        n_init_trials=run.n_init_trials,
        max_iter=run.max_iter,
        tol=run.tol,
        random_state_base=run.random_state_base,
        best_trial=run.best_trial,
        best_seed=run.best_seed,
        best_inertia=run.best_inertia,
        n_iterations=run.n_iterations,
        converged=run.converged,
        total_data=run.total_data,
        error_message=run.error_message,
        result_path=run.result_path,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
    )


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(
    run_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Delete a clustering run, its evaluations, and result files (Admin only)."""
    from app.models import SilhouetteEvaluation

    run = db.query(ClusteringRun).filter(ClusteringRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Clustering run tidak ditemukan")

    for ev in db.query(SilhouetteEvaluation).filter(SilhouetteEvaluation.clustering_run_id == run_id).all():
        if ev.result_path and Path(ev.result_path).exists():
            shutil.rmtree(ev.result_path, ignore_errors=True)
        db.delete(ev)

    if run.result_path and Path(run.result_path).exists():
        shutil.rmtree(run.result_path, ignore_errors=True)
    db.delete(run)
    db.commit()
    return None


# ─────────────────────── summary & stats ────────────────────────

@router.get("/runs/{run_id}/summary")
def get_summary(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    summary = svc.get_summary(run)
    analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first()
    return {
        "run_id": run.id,
        "analysis_id": run.analysis_id,
        "analysis_name": analysis.name if analysis else None,
        "dataset_name": analysis.dataset.filename_original if analysis and analysis.dataset else None,
        "status": run.status.value,
        "best_trial": run.best_trial,
        "best_seed": run.best_seed,
        "best_inertia": run.best_inertia,
        "n_iterations": run.n_iterations,
        "converged": run.converged,
        "total_data": run.total_data,
        "n_clusters": run.n_clusters,
        "init_method": run.init_method,
        "n_init_trials": run.n_init_trials,
        "max_iter": run.max_iter,
        "tol": run.tol,
        "random_state_base": run.random_state_base,
        "cluster_stats": summary.get("cluster_stats", {}),
        "centroids": summary.get("centroids", {}),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


@router.get("/runs/{run_id}/clusters")
def get_cluster_distribution(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    summary = svc.get_summary(run)
    cluster_stats = summary.get("cluster_stats", {})

    distribution = []
    for label in ["C1", "C2", "C3"]:
        st = cluster_stats.get(label, {})
        distribution.append({
            "cluster_label": label,
            "count": st.get("count", 0),
            "percentage": st.get("percentage", 0.0),
        })
    return {"distribution": distribution, "total": run.total_data}


@router.get("/runs/{run_id}/centroids")
def get_centroids(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    centroids = (
        db.query(ClusterCentroid)
        .filter(ClusterCentroid.run_id == run_id)
        .order_by(ClusterCentroid.cluster_label)
        .all()
    )
    return {
        "centroids": [
            {
                "cluster_label": c.cluster_label,
                "z_jam_mengajar": c.z_jam_mengajar,
                "z_jam_ekuivalen": c.z_jam_ekuivalen,
                "mean_jam_mengajar": c.mean_jam_mengajar,
                "mean_jam_ekuivalen": c.mean_jam_ekuivalen,
                "member_count": c.member_count,
            }
            for c in centroids
        ]
    }


@router.get("/runs/{run_id}/iterations")
def get_iterations(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    history = svc.get_centroid_history(run)
    return {"iterations": history, "total_iterations": len(history)}


@router.get("/runs/{run_id}/inertia-trials")
def get_inertia_trials(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    trials = svc.get_inertia_trials(run)
    return {"trials": trials, "best_trial": run.best_trial}


# ─────────────────────── results table & scatter ────────────────

@router.get("/runs/{run_id}/results")
def get_results(
    run_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=10000),
    search: str = Query(""),
    cluster: str = Query(""),
    school: str = Query(""),
    sort_col: str = Query(""),
    sort_dir: str = Query("asc"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    return svc.get_cluster_results(
        run,
        page=page,
        per_page=per_page,
        search=search,
        cluster_filter=cluster,
        school_filter=school,
        sort_col=sort_col,
        sort_dir=sort_dir,
    )


@router.get("/runs/{run_id}/schools")
def get_schools(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    return {"schools": svc.get_schools_list(run)}


# ─────────────────────── exports ─────────────────────────────────

@router.get("/runs/{run_id}/export/excel")
def export_excel(
    run_id: int,
    schools: Optional[list[str]] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    data = svc.build_export_excel(run, schools=schools)
    return StreamingResponse(
        iter([data]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=clustering_run_{run_id}.xlsx"},
    )


@router.get("/runs/{run_id}/export/pdf")
def export_pdf(
    run_id: int,
    schools: Optional[list[str]] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = _get_run_with_access(run_id, db, current_user)
    analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first()
    analysis_name = analysis.name if analysis else f"Analysis #{run.analysis_id}"
    dataset_name = analysis.dataset.filename_original if analysis and analysis.dataset else "-"
    data = svc.build_export_pdf(
        run,
        analysis_name=analysis_name,
        dataset_name=dataset_name,
        schools=schools,
    )
    return StreamingResponse(
        iter([data]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=clustering_run_{run_id}.pdf"},
    )


# ─────────────────────── access management ───────────────────────

@router.get("/analyses/{analysis_id}/access")
def list_access(
    analysis_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """List regular users who have been granted access to an analysis."""
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analisis tidak ditemukan")

    access_entries = (
        db.query(UserAnalysisAccess)
        .filter(UserAnalysisAccess.analysis_id == analysis_id)
        .all()
    )
    result = []
    for entry in access_entries:
        u = db.query(User).filter(User.id == entry.user_id).first()
        result.append({
            "user_id": entry.user_id,
            "username": u.username if u else "unknown",
            "granted_at": entry.granted_at.isoformat() if entry.granted_at else None,
        })
    return {"access": result}


@router.post("/analyses/{analysis_id}/access")
def grant_access(
    analysis_id: int,
    payload: AccessGrantRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Grant a user access to view an analysis and its clustering runs."""
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analisis tidak ditemukan")

    target = db.query(User).filter(User.id == payload.user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")

    existing = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == payload.user_id,
            UserAnalysisAccess.analysis_id == analysis_id,
        )
        .first()
    )
    if not existing:
        db.add(UserAnalysisAccess(
            user_id=payload.user_id,
            analysis_id=analysis_id,
            granted_by=admin.id,
        ))
        db.commit()
    return {"message": "Akses berhasil diberikan"}


@router.delete("/analyses/{analysis_id}/access/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_access(
    analysis_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Revoke a user's access to an analysis."""
    entry = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == user_id,
            UserAnalysisAccess.analysis_id == analysis_id,
        )
        .first()
    )
    if entry:
        db.delete(entry)
        db.commit()
    return None
