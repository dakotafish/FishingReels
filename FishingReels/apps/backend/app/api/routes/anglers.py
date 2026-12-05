from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.api.deps import AdminUser, CurrentUser, ManagedAngler, get_angler_service
from app.models.enums import UserType
from app.schemas.angler import AnglerCreate, AnglerRead, AnglerUpdate
from app.services.angler_service import AnglerService

router = APIRouter(prefix="/anglers", tags=["anglers"])


@router.post("", response_model=AnglerRead, status_code=status.HTTP_201_CREATED)
async def create_angler(
    payload: AnglerCreate,
    service: Annotated[AnglerService, Depends(get_angler_service)],
    _: AdminUser,
):
    """Admin only — anglers normally get a profile on first sign-in."""
    try:
        return await service.create(payload)
    except IntegrityError:
        # Slug race: two creates picked the same slug; the DB unique constraint
        # (uq_angler_slug) is the authoritative guard.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="An angler with this slug already exists.",
        )


@router.get("", response_model=list[AnglerRead])
async def list_anglers(
    service: Annotated[AnglerService, Depends(get_angler_service)],
):
    return await service.list_()


@router.get("/{slug}", response_model=AnglerRead)
async def get_angler(
    slug: str,
    service: Annotated[AnglerService, Depends(get_angler_service)],
):
    angler = await service.get_by_slug(slug)
    if angler is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Angler not found")
    return angler


@router.patch("/{slug}", response_model=AnglerRead)
async def update_angler(
    slug: str,
    payload: AnglerUpdate,
    service: Annotated[AnglerService, Depends(get_angler_service)],
    user: CurrentUser,
    _: ManagedAngler,
):
    # Owners edit their profile; lifecycle status is an admin decision.
    if "status" in payload.model_fields_set and user.user_type != UserType.admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Only admins can change status"
        )
    angler = await service.update(slug, payload)
    if angler is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Angler not found")
    return angler
