"""
Project SANJOG — Offer Generation Tools
Tools for creating, storing, and managing product offers.
"""

import logging
from datetime import datetime, timezone

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.offer import Offer

logger = logging.getLogger("sanjog.tools.offer")


@tool
async def store_offer(
    customer_id: int,
    product_name: str,
    offer_text: str,
    conversion_probability: float,
    source_agent: str = "acquisition_agent",
) -> dict:
    """
    Store a generated offer in the database.
    Called by the Acquisition Agent after scoring a lead.
    """
    async with async_session_factory() as session:
        offer = Offer(
            customer_id=customer_id,
            product_name=product_name,
            offer_text=offer_text,
            conversion_probability=min(max(conversion_probability, 0.0), 1.0),
            source_agent=source_agent,
            status="pending",
            created_at=datetime.utcnow(),
        )
        session.add(offer)
        await session.commit()

        logger.info(f"Offer stored: {product_name} for customer {customer_id} (p={conversion_probability:.2f})")

        return {
            "status": "success",
            "offer_id": offer.id,
            "customer_id": customer_id,
            "product_name": product_name,
            "conversion_probability": conversion_probability,
        }


@tool
async def update_offer_status(offer_id: int, new_status: str) -> dict:
    """Update the status of an existing offer."""
    valid_statuses = ["pending", "sent", "accepted", "rejected", "expired"]
    if new_status not in valid_statuses:
        return {"error": f"Invalid status. Must be one of: {valid_statuses}"}

    async with async_session_factory() as session:
        result = await session.execute(
            select(Offer).where(Offer.id == offer_id)
        )
        offer = result.scalar_one_or_none()

        if not offer:
            return {"error": f"Offer {offer_id} not found"}

        offer.status = new_status
        await session.commit()

        return {
            "status": "success",
            "offer_id": offer_id,
            "new_status": new_status,
        }


OFFER_TOOLS = [store_offer, update_offer_status]
