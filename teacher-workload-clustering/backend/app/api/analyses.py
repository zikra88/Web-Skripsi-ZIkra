"""
Analyses router (stub — full clustering logic added in later prompts).
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Analysis, Dataset, User, RoleEnum, UserAnalysisAccess
from app.schemas.analyses import AnalysisCreate, AnalysisResponse
from app.api.deps import get_current_user, require_admin

router = APIRouter(prefix="/analyses", tags=["analyses"])


def _can_access(user: User, analysis: Analysis, db: Session) -> bool:
    if user.role == RoleEnum.admin:
        return True
    access = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == user.id,
            UserAnalysisAccess.analysis_id == analysis.id,
        )
        .first()
    )
    return access is not None


@router.get("/", response_model=list[AnalysisResponse])
def list_analyses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == RoleEnum.admin:
        return db.query(Analysis).order_by(Analysis.created_at.desc()).all()

    # Regular users: only accessible ones
    access_ids = (
        db.query(UserAnalysisAccess.analysis_id)
        .filter(UserAnalysisAccess.user_id == current_user.id)
        .all()
    )
    ids = [a[0] for a in access_ids]
    return (
        db.query(Analysis)
        .filter(Analysis.id.in_(ids))
        .order_by(Analysis.created_at.desc())
        .all()
    )


@router.post("/", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
def create_analysis(
    payload: AnalysisCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    dataset = db.query(Dataset).filter(Dataset.id == payload.dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    analysis = Analysis(
        dataset_id=payload.dataset_id,
        created_by=current_user.id,
        name=payload.name,
        description=payload.description,
        n_clusters=payload.n_clusters,
        max_iter=payload.max_iter,
        random_state=payload.random_state,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


@router.get("/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if not _can_access(current_user, analysis, db):
        raise HTTPException(status_code=403, detail="Access denied")
    return analysis


@router.post("/{analysis_id}/grant/{user_id}", status_code=status.HTTP_200_OK)
def grant_access(
    analysis_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    analysis = db.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    existing = (
        db.query(UserAnalysisAccess)
        .filter(
            UserAnalysisAccess.user_id == user_id,
            UserAnalysisAccess.analysis_id == analysis_id,
        )
        .first()
    )
    if not existing:
        db.add(
            UserAnalysisAccess(
                user_id=user_id,
                analysis_id=analysis_id,
                granted_by=admin.id,
            )
        )
        db.commit()
    return {"message": "Access granted"}
