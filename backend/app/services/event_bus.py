"""
Project SANJOG — Event Bus Service
Redis pub/sub event bus for agent-to-agent communication.
"""

import json
import logging
from datetime import datetime, timezone

from app.redis_client import publish_event as redis_publish, get_redis

logger = logging.getLogger("sanjog.services.event_bus")


async def emit_event(
    source_agent: str,
    event_type: str,
    customer_id: int,
    payload: dict,
) -> dict:
    """
    Emit an event to the agent event bus.
    The orchestrator listens to these events and routes to appropriate agents.
    """
    event = {
        "source_agent": source_agent,
        "event_type": event_type,
        "customer_id": customer_id,
        "payload": payload,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    await redis_publish(event)
    logger.info(f"Event emitted: {source_agent} -> {event_type} for customer {customer_id}")

    return event


# Standard event types
EVENT_CUSTOMER_PREFERENCES = "customer_preferences"
EVENT_ONBOARDING_COMPLETE = "onboarding_complete"
EVENT_USAGE_PATTERNS = "usage_patterns"
EVENT_FEATURE_ADOPTION = "feature_adoption"
EVENT_FRICTION_POINTS = "friction_points"
EVENT_SATISFACTION_SCORE = "satisfaction_score"
EVENT_ENGAGEMENT_SCORE = "engagement_score"
EVENT_UPSELL_SIGNAL = "upsell_signal"
EVENT_CHURN_RISK_DETECTED = "churn_risk_detected"
EVENT_WIN_BACK_OFFER = "win_back_offer_requested"
EVENT_PROACTIVE_OUTREACH = "proactive_outreach_requested"
EVENT_RM_ESCALATION = "rm_escalation_requested"
