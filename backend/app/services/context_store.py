"""
Project SANJOG — Context Store Service
Redis-backed shared context for agent-to-agent state handoff.
"""

import json
import logging
from datetime import datetime, timezone

from app.redis_client import get_context, set_context, update_context, publish_event

logger = logging.getLogger("sanjog.services.context_store")


async def publish_agent_event(
    customer_id: int,
    source_agent: str,
    event_type: str,
    payload: dict,
) -> None:
    """
    Publish an agent event to both the Redis pub/sub bus and update
    the customer's shared context store.
    """
    event = {
        "customer_id": customer_id,
        "source_agent": source_agent,
        "event_type": event_type,
        "payload": payload,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    # Publish to pub/sub channel for real-time listeners
    await publish_event(event)

    # Also update the customer's context store with relevant data
    context_updates = {
        f"latest_{event_type}": payload,
        f"last_agent": source_agent,
        f"last_event_time": event["timestamp"],
    }
    await update_context(customer_id, context_updates)

    logger.info(f"Agent event published: {source_agent} -> {event_type} for customer {customer_id}")


async def get_customer_context(customer_id: int) -> dict:
    """
    Retrieve the full shared context for a customer.
    This includes data from all agents that have interacted with this customer.
    """
    context = await get_context(customer_id)
    return context or {}
