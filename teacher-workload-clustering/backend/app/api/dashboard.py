"""
Dashboard router — summary statistics, cluster distribution, recent activities.
Role-aware: admin sees all, user sees only granted analyses.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
import json
import os

from app.core.database import get_db
from app.models import Analysis, Dataset, User, UserAnalysisAccess, AnalysisStatusEnum
from app.api.deps import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _get_accessible_analyses(db: Session, user: User):
    """Return query of analyses the current user may see."""
    if user.role.value == "admin":
        return db.query(Analysis)
    # Regular user: only analyses with explicit access grant
    granted_ids = (
        db.query(UserAnalysisAccess.analysis_id)
        .filter(UserAnalysisAccess.user_id == user.id)
        .subquery()
    )
    return db.query(Analysis).filter(Analysis.id.in_(granted_ids))


def _latest_completed(db: Session, user: User):
    """Return the most recent completed analysis the user can see, or None."""
    return (
        _get_accessible_analyses(db, user)
        .filter(Analysis.status == AnalysisStatusEnum.completed)
        .order_by(Analysis.created_at.desc())
        .first()
    )


def _load_cluster_distribution(analysis: Analysis):
    """
    Load cluster distribution from result JSON file.
    Expected structure in result JSON:
      { "cluster_distribution": [{"label": "Cluster 1", "count": 20, "pct": 40.0}, ...] }
    Returns [] if file not found or structure missing.
    """
    if not analysis or not analysis.result_path:
        return []
    try:
        path = analysis.result_path
        # result_path may store the directory; look for summary.json inside
        if os.path.isdir(path):
            path = os.path.join(path, "summary.json")
        if not os.path.isfile(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("cluster_distribution", [])
    except Exception:
        return []


# ─────────────────────────── Summary ───────────────────────────────────────

@router.get("/summary")
def get_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Four stat cards:
    - total_teachers   : row_count of dataset in latest completed analysis
    - total_clusters   : n_clusters of latest completed analysis
    - silhouette_score : from latest completed analysis
    - total_analyses   : count of analyses user can access
    """
    latest = _latest_completed(db, current_user)
    total = _get_accessible_analyses(db, current_user).count()

    if latest:
        teacher_count = latest.dataset.row_count if latest.dataset else None
        return {
            "total_teachers": teacher_count,
            "total_clusters": latest.n_clusters,
            "silhouette_score": round(latest.silhouette_score, 4) if latest.silhouette_score is not None else None,
            "total_analyses": total,
            "latest_analysis": {
                "id": latest.id,
                "name": latest.name,
                "dataset_name": latest.dataset.filename_original if latest.dataset else None,
                "created_at": latest.created_at.isoformat() if latest.created_at else None,
                "completed_at": latest.completed_at.isoformat() if latest.completed_at else None,
                "n_clusters": latest.n_clusters,
                "row_count": latest.dataset.row_count if latest.dataset else None,
            },
        }

    return {
        "total_teachers": None,
        "total_clusters": None,
        "silhouette_score": None,
        "total_analyses": total,
        "latest_analysis": None,
    }


# ─────────────────────── Cluster distribution ──────────────────────────────

@router.get("/cluster-distribution")
def get_cluster_distribution(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns cluster distribution data for the latest completed analysis.
    If no result file exists yet returns empty list.
    """
    latest = _latest_completed(db, current_user)
    distribution = _load_cluster_distribution(latest)
    return {
        "analysis_id": latest.id if latest else None,
        "analysis_name": latest.name if latest else None,
        "distribution": distribution,
    }


# ─────────────────────── Recent activities ─────────────────────────────────

@router.get("/recent-activities")
def get_recent_activities(
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Recent analyses the user can access, ordered by created_at desc.
    """
    analyses = (
        _get_accessible_analyses(db, current_user)
        .order_by(Analysis.created_at.desc())
        .limit(limit)
        .all()
    )

    items = []
    for a in analyses:
        items.append({
            "id": a.id,
            "name": a.name,
            "dataset_name": a.dataset.filename_original if a.dataset else None,
            "dataset_row_count": a.dataset.row_count if a.dataset else None,
            "status": a.status.value,
            "n_clusters": a.n_clusters,
            "silhouette_score": round(a.silhouette_score, 4) if a.silhouette_score is not None else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        })
    return {"activities": items, "total": len(items)}
