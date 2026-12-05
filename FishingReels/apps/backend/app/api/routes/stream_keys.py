"""Stream-key management for an angler.

Every handler is gated on "caller manages this angler" (owner or admin) via
``ManagedAngler``. The secret is still returned only once (at mint), listings
carry a 4-char hint, and revocation replaces leaked keys.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import ManagedAngler, get_stream_key_service
from app.schemas.stream import StreamKeyListItem, StreamKeyRead
from app.services.stream_key_service import StreamKeyService

router = APIRouter(prefix="/anglers/{slug}/stream-keys", tags=["stream-keys"])


@router.post("", response_model=StreamKeyRead, status_code=status.HTTP_201_CREATED)
async def create_stream_key(
    angler: ManagedAngler,
    key_service: Annotated[StreamKeyService, Depends(get_stream_key_service)],
):
    """Mint a key. The only response that ever contains the full secret."""
    return await key_service.create_for_angler(angler.id)


@router.get("", response_model=list[StreamKeyListItem])
async def list_stream_keys(
    angler: ManagedAngler,
    key_service: Annotated[StreamKeyService, Depends(get_stream_key_service)],
):
    return await key_service.list_for_angler(angler.id)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_stream_key(
    key_id: uuid.UUID,
    angler: ManagedAngler,
    key_service: Annotated[StreamKeyService, Depends(get_stream_key_service)],
) -> None:
    if not await key_service.revoke(angler.id, key_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Stream key not found")
