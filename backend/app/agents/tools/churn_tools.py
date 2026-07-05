"""
Project SANJOG — Churn Scoring Tools
Tools for computing, storing, and acting on churn risk scores.
"""

import logging
from datetime import datetime, timezone

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.churn_score import ChurnScore
from app.models.engagement_event import EngagementEvent

logger = logging.getLogger("sanjog.tools.churn")


@tool
async def store_churn_score(
    customer_id: int,
    score: float,
    risk_level: str,
    triggered_action: str = None,
) -> dict:
    """
    Store a churn risk score for a customer.
    Risk levels: low, medium, high, critical.
    Triggered actions: win_back_offer, proactive_outreach, rm_escalation.
    """
    valid_levels = ["low", "medium", "high", "critical"]
    if risk_level not in valid_levels:
        return {"error": f"Invalid risk_level. Must be one of: {valid_levels}"}

    async with async_session_factory() as session:
        churn = ChurnScore(
            customer_id=customer_id,
            score=min(max(score, 0.0), 1.0),
            risk_level=risk_level,
            triggered_action=triggered_action,
            created_at=datetime.utcnow(),
        )
        session.add(churn)
        await session.commit()

        logger.info(f"Churn score stored: customer {customer_id}, score={score:.2f}, risk={risk_level}")

        return {
            "status": "success",
            "churn_score_id": churn.id,
            "customer_id": customer_id,
            "score": score,
            "risk_level": risk_level,
            "triggered_action": triggered_action,
        }


@tool
async def log_engagement_event(
    customer_id: int,
    agent_source: str,
    event_type: str,
    payload: dict,
) -> dict:
    """
    Log an agent-to-agent engagement event.
    This creates the audit trail that proves agentic collaboration.
    """
    async with async_session_factory() as session:
        event = EngagementEvent(
            customer_id=customer_id,
            agent_source=agent_source,
            event_type=event_type,
            payload_json=payload,
            created_at=datetime.utcnow(),
        )
        session.add(event)
        await session.commit()

        logger.info(f"Engagement event logged: {agent_source} -> {event_type} for customer {customer_id}")

        return {
            "status": "success",
            "event_id": event.id,
            "agent_source": agent_source,
            "event_type": event_type,
        }


@tool
async def get_churn_history(customer_id: int) -> dict:
    """Get churn score history for a customer."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(ChurnScore)
            .where(ChurnScore.customer_id == customer_id)
            .order_by(ChurnScore.created_at.desc())
        )
        scores = result.scalars().all()

        return {
            "customer_id": customer_id,
            "score_count": len(scores),
            "scores": [
                {
                    "id": s.id,
                    "score": s.score,
                    "risk_level": s.risk_level,
                    "triggered_action": s.triggered_action,
                    "re_engagement_tracked": s.re_engagement_tracked,
                    "created_at": str(s.created_at),
                }
                for s in scores
            ],
        }


CHURN_TOOLS = [store_churn_score, log_engagement_event, get_churn_history]
