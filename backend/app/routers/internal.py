"""
Project SANJOG — Internal Router
Agent-to-agent event endpoints (not exposed publicly in production).
"""

import logging

from fastapi import APIRouter, Depends

from app.auth.dependencies import require_any_role
from app.schemas.auth import TokenPayload
from app.redis_client import get_context, set_context, publish_event

logger = logging.getLogger("sanjog.routers.internal")

router = APIRouter()


@router.post("/events/publish")
async def publish_internal_event(
    event: dict,
    user: TokenPayload = Depends(require_any_role),
):
    """Publish an event to the agent event bus."""
    await publish_event(event)
    return {"status": "published"}


@router.get("/context/{customer_id}")
async def get_customer_context(
    customer_id: int,
    user: TokenPayload = Depends(require_any_role),
):
    """Get the shared cross-agent context for a customer."""
    context = await get_context(customer_id)
    return {"customer_id": customer_id, "context": context or {}}


@router.put("/context/{customer_id}")
async def update_customer_context(
    customer_id: int,
    data: dict,
    user: TokenPayload = Depends(require_any_role),
):
    """Update the shared context for a customer."""
    await set_context(customer_id, data)
    return {"status": "updated", "customer_id": customer_id}
