"""
Project SANJOG — Survey & Ticket Tools
Tools for ingesting surveys, creating tickets, and managing promotion suppression.
"""

import logging
from datetime import datetime, timezone

from langchain_core.tools import tool
from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.survey import Survey
from app.models.ticket import Ticket

logger = logging.getLogger("sanjog.tools.survey")


@tool
async def store_survey_analysis(
    survey_id: int,
    sentiment: str,
    reason_extracted: str,
) -> dict:
    """
    Store AI-analyzed sentiment and reason extraction on an existing survey.
    Called by the Insight Agent after processing a survey.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Survey).where(Survey.id == survey_id)
        )
        survey = result.scalar_one_or_none()

        if not survey:
            return {"error": f"Survey {survey_id} not found"}

        survey.sentiment = sentiment
        survey.reason_extracted = reason_extracted
        await session.commit()

        return {
            "status": "success",
            "survey_id": survey_id,
            "sentiment": sentiment,
            "reason_extracted": reason_extracted,
        }


@tool
async def create_support_ticket(
    customer_id: int,
    source_survey_id: int,
    description: str,
    suppress_promotions: bool = True,
) -> dict:
    """
    Create a support ticket from a negative survey.
    Optionally suppress promotional offers for the customer until resolved.
    """
    async with async_session_factory() as session:
        ticket = Ticket(
            customer_id=customer_id,
            source_survey_id=source_survey_id,
            status="open",
            suppress_promotions=suppress_promotions,
            description=description,
            created_at=datetime.utcnow(),
        )
        session.add(ticket)
        await session.commit()

        logger.info(
            f"Ticket created for customer {customer_id} from survey {source_survey_id}, "
            f"suppress_promotions={suppress_promotions}"
        )

        return {
            "status": "success",
            "ticket_id": ticket.id,
            "customer_id": customer_id,
            "suppress_promotions": suppress_promotions,
            "message": f"Support ticket #{ticket.id} created. "
                       f"{'Promotional offers suppressed until resolution.' if suppress_promotions else ''}",
        }


@tool
async def resolve_ticket(ticket_id: int) -> dict:
    """
    Resolve a support ticket and lift any promotion suppression.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Ticket).where(Ticket.id == ticket_id)
        )
        ticket = result.scalar_one_or_none()

        if not ticket:
            return {"error": f"Ticket {ticket_id} not found"}

        ticket.status = "resolved"
        ticket.suppress_promotions = False
        ticket.resolved_at = datetime.utcnow()
        await session.commit()

        return {
            "status": "success",
            "ticket_id": ticket_id,
            "message": "Ticket resolved. Promotion suppression lifted.",
        }


@tool
async def get_open_tickets(customer_id: int = None) -> dict:
    """Get open/in-progress tickets, optionally filtered by customer."""
    async with async_session_factory() as session:
        query = select(Ticket).where(Ticket.status != "resolved")
        if customer_id:
            query = query.where(Ticket.customer_id == customer_id)
        query = query.order_by(Ticket.created_at.desc())

        result = await session.execute(query)
        tickets = result.scalars().all()

        return {
            "ticket_count": len(tickets),
            "tickets": [
                {
                    "id": t.id,
                    "customer_id": t.customer_id,
                    "status": t.status,
                    "suppress_promotions": t.suppress_promotions,
                    "description": t.description,
                    "created_at": str(t.created_at),
                }
                for t in tickets
            ],
        }


SURVEY_TOOLS = [store_survey_analysis, create_support_ticket, resolve_ticket, get_open_tickets]
