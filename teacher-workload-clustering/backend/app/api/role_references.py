"""
Role References router (Admin write, Authenticated read).
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import RoleReference, User
from app.schemas.role_references import (
    RoleReferenceCreate,
    RoleReferenceUpdate,
    RoleReferenceResponse,
)
from app.api.deps import get_current_user, require_admin

router = APIRouter(prefix="/role-references", tags=["role-references"])


@router.get("/", response_model=list[RoleReferenceResponse])
def list_role_references(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(RoleReference).order_by(RoleReference.nama_jabatan).all()


@router.post("/", response_model=RoleReferenceResponse, status_code=status.HTTP_201_CREATED)
def create_role_reference(
    payload: RoleReferenceCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    existing = (
        db.query(RoleReference)
        .filter(RoleReference.nama_jabatan == payload.nama_jabatan)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Jabatan already exists")

    ref = RoleReference(**payload.model_dump())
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
        raise HTTPException(status_code=404, detail="Role reference not found")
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
        raise HTTPException(status_code=404, detail="Role reference not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ref, field, value)

    db.commit()
    db.refresh(ref)
    return ref


@router.delete("/{ref_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role_reference(
    ref_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    ref = db.query(RoleReference).filter(RoleReference.id == ref_id).first()
    if not ref:
        raise HTTPException(status_code=404, detail="Role reference not found")
    db.delete(ref)
    db.commit()
