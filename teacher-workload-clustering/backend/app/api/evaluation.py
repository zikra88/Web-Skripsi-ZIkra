"""
Silhouette Score Evaluation API endpoints.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.core.database import SessionLocal, get_db
from app.models import (
    Analysis,
    AnalysisStatusEnum,
    ClusteringRun,
    ClusteringStatusEnum,
    EvaluationStatusEnum,
    RoleEnum,
    SilhouetteClusterStatistic,
    SilhouetteEvaluation,
    SilhouetteSampleResult,
    User,
    UserAnalysisAccess,
)
from app.schemas.evaluation import (
    AvailableClusteringRun,
    ClusterStatisticResponse,
    EvaluationListItem,
    EvaluationRunResponse,
    InterpretationResponse,
    SampleResultResponse,
)
from app.services import evaluation as svc

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


# ─────────────────────── access helpers ─────────────────────────

def _can_access_run(user: User, run: ClusteringRun, db: Session) -> bool:
    """Admin bypasses; regular user needs UserAnalysisAccess for the linked analysis."""
    if user.role == RoleEnum.admin:
        return True
    if not run.analysis_id:
        return False
    access = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == user.id,
            UserAnalysisAccess.analysis_id == run.analysis_id,
        )
        .first()
    )
    return access is not None


def _get_run_checked(run_id: int, db: Session, current_user: User) -> ClusteringRun:
    run = db.query(ClusteringRun).filter(ClusteringRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Clustering run tidak ditemukan")
    if not _can_access_run(current_user, run, db):
        raise HTTPException(status_code=403, detail="Akses ditolak")
    return run


def _get_eval_checked(eval_id: int, db: Session, current_user: User) -> SilhouetteEvaluation:
    ev = db.query(SilhouetteEvaluation).filter(SilhouetteEvaluation.id == eval_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evaluasi tidak ditemukan")
    run = db.query(ClusteringRun).filter(ClusteringRun.id == ev.clustering_run_id).first()
    if not run or not _can_access_run(current_user, run, db):
        raise HTTPException(status_code=403, detail="Akses ditolak")
    return ev


# ─────────────────────── background worker ──────────────────────

def _run_evaluation_background(eval_id: int):
    """Execute evaluation in a background thread with its own DB session."""
    db = SessionLocal()
    try:
        ev = db.query(SilhouetteEvaluation).filter(SilhouetteEvaluation.id == eval_id).first()
        if not ev:
            return
        svc.execute_evaluation(db, ev)
    except Exception:
        pass
    finally:
        db.close()


# ─────────────────────── available runs ─────────────────────────

@router.get("/available-runs", response_model=list[AvailableClusteringRun])
def list_available_runs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return completed ClusteringRuns accessible to the current user.
    Admin sees all; regular users see only runs linked to their granted analyses.
    """
    q = db.query(ClusteringRun).filter(ClusteringRun.status == ClusteringStatusEnum.completed)

    if current_user.role != RoleEnum.admin:
        access_ids = (
            db.query(UserAnalysisAccess.analysis_id)
            .filter(UserAnalysisAccess.user_id == current_user.id)
            .all()
        )
        ids = [a[0] for a in access_ids]
        q = q.filter(ClusteringRun.analysis_id.in_(ids))

    runs = q.order_by(ClusteringRun.created_at.desc(), ClusteringRun.id.desc()).all()

    result: list[AvailableClusteringRun] = []
    for run in runs:
        analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first() if run.analysis_id else None

        # Latest evaluation for this run
        latest_ev = (
            db.query(SilhouetteEvaluation)
            .filter(
                SilhouetteEvaluation.clustering_run_id == run.id,
                SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
            )
            .order_by(SilhouetteEvaluation.id.desc())
            .first()
        )

        # Count members from first centroid
        from app.models import ClusterCentroid
        total_data = None
        centroids = db.query(ClusterCentroid).filter(ClusterCentroid.run_id == run.id).all()
        if centroids:
            total_data = sum(c.member_count or 0 for c in centroids)

        result.append(AvailableClusteringRun(
            run_id=run.id,
            analysis_id=run.analysis_id or 0,
            analysis_name=analysis.name if analysis else None,
            dataset_name=analysis.dataset.filename_original if analysis and analysis.dataset else None,
            clustering_date=run.created_at,
            total_data=total_data,
            has_evaluation=latest_ev is not None,
            latest_evaluation_id=latest_ev.id if latest_ev else None,
            latest_evaluation_score=latest_ev.score_overall if latest_ev else None,
        ))

    return result


# ─────────────────────── calculate evaluation ───────────────────

@router.post("/runs/{run_id}/calculate", status_code=status.HTTP_201_CREATED)
def calculate_evaluation(
    run_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Start Silhouette Score evaluation for a completed clustering run. Admin only.
    Creates a new SilhouetteEvaluation record and runs it in the background.
    """
    run = db.query(ClusteringRun).filter(ClusteringRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Clustering run tidak ditemukan")
    if run.status != ClusteringStatusEnum.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Clustering run belum selesai (status={run.status.value if run.status else 'unknown'})",
        )

    # Create evaluation record
    ev = SilhouetteEvaluation(
        clustering_run_id=run.id,
        created_by=admin.id,
        status=EvaluationStatusEnum.pending,
        metric="euclidean",
        n_clusters=3,
        started_at=datetime.now(timezone.utc),
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    eval_id = ev.id

    t = threading.Thread(target=_run_evaluation_background, args=(eval_id,), daemon=True)
    t.start()

    return {
        "evaluation_id": eval_id,
        "clustering_run_id": run_id,
        "status": "pending",
        "message": "Evaluasi Silhouette Score sedang diproses di latar belakang.",
    }


# ─────────────────────── get evaluation for run ─────────────────

@router.get("/runs/{run_id}", response_model=EvaluationRunResponse)
def get_evaluation_for_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the latest evaluation for a given clustering run (or 404)."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(SilhouetteEvaluation.clustering_run_id == run.id)
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi untuk run ini")
    return ev


@router.get("/runs/{run_id}/summary")
def get_evaluation_summary(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Full summary dict for the latest completed evaluation of a run."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(
            SilhouetteEvaluation.clustering_run_id == run.id,
            SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
        )
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi selesai untuk run ini")

    analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first() if run.analysis_id else None
    stats = (
        db.query(SilhouetteClusterStatistic)
        .filter(SilhouetteClusterStatistic.evaluation_id == ev.id)
        .all()
    )

    return {
        "evaluation_id": ev.id,
        "clustering_run_id": run.id,
        "analysis_id": run.analysis_id,
        "analysis_name": analysis.name if analysis else None,
        "dataset_name": analysis.dataset.filename_original if analysis and analysis.dataset else None,
        "status": ev.status.value,
        "score_overall": ev.score_overall,
        "score_min": ev.score_min,
        "score_max": ev.score_max,
        "n_negative": ev.n_negative,
        "n_evaluated": ev.n_evaluated,
        "n_clusters": ev.n_clusters,
        "metric": ev.metric,
        "started_at": ev.started_at.isoformat() if ev.started_at else None,
        "completed_at": ev.completed_at.isoformat() if ev.completed_at else None,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
        "cluster_statistics": [
            {
                "cluster_label": s.cluster_label,
                "member_count": s.member_count,
                "score_mean": s.score_mean,
                "score_min": s.score_min,
                "score_max": s.score_max,
            }
            for s in sorted(stats, key=lambda x: x.cluster_label)
        ],
    }


@router.get("/runs/{run_id}/cluster-statistics", response_model=list[ClusterStatisticResponse])
def get_cluster_statistics(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cluster-level silhouette statistics for the latest completed evaluation."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(
            SilhouetteEvaluation.clustering_run_id == run.id,
            SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
        )
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi selesai untuk run ini")

    stats = (
        db.query(SilhouetteClusterStatistic)
        .filter(SilhouetteClusterStatistic.evaluation_id == ev.id)
        .all()
    )
    return [
        ClusterStatisticResponse(
            evaluation_id=s.evaluation_id,
            cluster_label=s.cluster_label,
            member_count=s.member_count,
            score_mean=s.score_mean,
            score_min=s.score_min,
            score_max=s.score_max,
        )
        for s in sorted(stats, key=lambda x: x.cluster_label)
    ]


@router.get("/runs/{run_id}/silhouette-plot")
def get_silhouette_plot_data(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Grouped + sorted silhouette data for the custom SVG plot."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(
            SilhouetteEvaluation.clustering_run_id == run.id,
            SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
        )
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi selesai untuk run ini")

    return svc.get_silhouette_plot_data(db, ev)


@router.get("/runs/{run_id}/samples")
def get_samples(
    run_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    search: Optional[str] = Query(None),
    cluster_filter: Optional[str] = Query(None),
    sort_by: Optional[str] = Query("row_index"),
    sort_dir: Optional[str] = Query("asc"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Paginated, searchable sample results for the latest completed evaluation."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(
            SilhouetteEvaluation.clustering_run_id == run.id,
            SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
        )
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi selesai untuk run ini")

    q = db.query(SilhouetteSampleResult).filter(SilhouetteSampleResult.evaluation_id == ev.id)

    if search:
        pattern = f"%{search}%"
        q = q.filter(
            SilhouetteSampleResult.nama_guru.ilike(pattern)
            | SilhouetteSampleResult.nama_sekolah.ilike(pattern)
        )

    if cluster_filter and cluster_filter in ("C1", "C2", "C3"):
        q = q.filter(SilhouetteSampleResult.cluster_label == cluster_filter)

    total = q.count()

    # Sorting
    sort_col = SilhouetteSampleResult.row_index
    if sort_by == "silhouette_value":
        sort_col = SilhouetteSampleResult.silhouette_value
    elif sort_by == "cluster_label":
        sort_col = SilhouetteSampleResult.cluster_label
    elif sort_by == "nama_guru":
        sort_col = SilhouetteSampleResult.nama_guru
    elif sort_by == "z_jam_mengajar":
        sort_col = SilhouetteSampleResult.z_jam_mengajar
    elif sort_by == "z_jam_ekuivalen":
        sort_col = SilhouetteSampleResult.z_jam_ekuivalen

    if sort_dir == "desc":
        q = q.order_by(sort_col.desc())
    else:
        q = q.order_by(sort_col.asc())

    items = q.offset((page - 1) * page_size).limit(page_size).all()

    return {
        "evaluation_id": ev.id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "evaluation_id": s.evaluation_id,
                "row_index": s.row_index,
                "no": s.row_index + 1,
                "nama_guru": s.nama_guru,
                "nama_sekolah": s.nama_sekolah,
                "cluster_label": s.cluster_label,
                "z_jam_mengajar": s.z_jam_mengajar,
                "z_jam_ekuivalen": s.z_jam_ekuivalen,
                "silhouette_value": s.silhouette_value,
            }
            for s in items
        ],
    }


@router.get("/runs/{run_id}/interpretation", response_model=InterpretationResponse)
def get_interpretation(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Auto-generated interpretation text for the latest completed evaluation."""
    run = _get_run_checked(run_id, db, current_user)
    ev = (
        db.query(SilhouetteEvaluation)
        .filter(
            SilhouetteEvaluation.clustering_run_id == run.id,
            SilhouetteEvaluation.status == EvaluationStatusEnum.completed,
        )
        .order_by(SilhouetteEvaluation.id.desc())
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Belum ada evaluasi selesai untuk run ini")

    result = svc.get_interpretation(db, ev)
    return InterpretationResponse(**result)


# ─────────────────────── history ────────────────────────────────

@router.get("/history", response_model=list[EvaluationListItem])
def list_evaluation_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """All evaluations accessible to the current user, newest first."""
    q = db.query(SilhouetteEvaluation)

    if current_user.role != RoleEnum.admin:
        access_ids = (
            db.query(UserAnalysisAccess.analysis_id)
            .filter(UserAnalysisAccess.user_id == current_user.id)
            .all()
        )
        ids = [a[0] for a in access_ids]
        # Filter via clustering_run → analysis_id
        accessible_run_ids = (
            db.query(ClusteringRun.id)
            .filter(ClusteringRun.analysis_id.in_(ids))
            .all()
        )
        run_ids = [r[0] for r in accessible_run_ids]
        q = q.filter(SilhouetteEvaluation.clustering_run_id.in_(run_ids))

    evaluations = q.order_by(SilhouetteEvaluation.id.desc()).all()

    result: list[EvaluationListItem] = []
    for ev in evaluations:
        run = db.query(ClusteringRun).filter(ClusteringRun.id == ev.clustering_run_id).first()
        analysis = db.query(Analysis).filter(Analysis.id == run.analysis_id).first() if run and run.analysis_id else None
        creator = db.query(User).filter(User.id == ev.created_by).first()

        result.append(EvaluationListItem(
            id=ev.id,
            clustering_run_id=ev.clustering_run_id,
            status=ev.status.value if ev.status else "unknown",
            score_overall=ev.score_overall,
            n_evaluated=ev.n_evaluated,
            n_clusters=ev.n_clusters,
            created_at=ev.created_at,
            completed_at=ev.completed_at,
            analysis_id=run.analysis_id if run else None,
            analysis_name=analysis.name if analysis else None,
            dataset_name=analysis.dataset.filename_original if analysis and analysis.dataset else None,
            created_by_username=creator.username if creator else None,
        ))

    return result


@router.get("/history/{eval_id}", response_model=EvaluationRunResponse)
def get_evaluation_detail(
    eval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a specific evaluation by its own ID."""
    ev = _get_eval_checked(eval_id, db, current_user)
    return ev


# ─────────────────────── export ─────────────────────────────────

@router.get("/{eval_id}/export/excel")
def export_evaluation_excel(
    eval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export evaluation results as Excel (.xlsx) with 5 sheets."""
    ev = _get_eval_checked(eval_id, db, current_user)
    if ev.status != EvaluationStatusEnum.completed:
        raise HTTPException(status_code=400, detail="Evaluasi belum selesai")

    buf = svc.build_export_excel(db, ev)
    filename = f"evaluasi_silhouette_run{ev.clustering_run_id}_eval{ev.id}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{eval_id}/export/pdf")
def export_evaluation_pdf(
    eval_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export evaluation summary as PDF."""
    ev = _get_eval_checked(eval_id, db, current_user)
    if ev.status != EvaluationStatusEnum.completed:
        raise HTTPException(status_code=400, detail="Evaluasi belum selesai")

    buf = svc.build_export_pdf(db, ev)
    filename = f"evaluasi_silhouette_run{ev.clustering_run_id}_eval{ev.id}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
