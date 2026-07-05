"""
Project SANJOG — Redis Client
Handles two concerns:
  1. Customer Context Store — shared short-term memory between agents
  2. Event Bus — pub/sub channel for agent-to-agent event handoffs
  3. Token Store — JWT token blacklist/rotation (separate DB)
"""

import json
import redis.asyncio as aioredis
from app.config import get_settings

settings = get_settings()

# --- Connection Pools ---

# Main Redis pool (DB 0) — context store + event bus
_redis_pool: aioredis.Redis | None = None

# Token Redis pool (DB 1) — JWT token management
_token_pool: aioredis.Redis | None = None


async def init_redis() -> None:
    """Initialize Redis connection pools. Called on app startup."""
    global _redis_pool, _token_pool

    _redis_pool = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=0,
        decode_responses=True,
    )

    _token_pool = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_token_db,
        decode_responses=True,
    )


async def close_redis() -> None:
    """Close Redis connection pools. Called on app shutdown."""
    global _redis_pool, _token_pool
    if _redis_pool:
        await _redis_pool.close()
    if _token_pool:
        await _token_pool.close()


def get_redis() -> aioredis.Redis:
    """Get the main Redis connection."""
    if _redis_pool is None:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return _redis_pool


def get_token_redis() -> aioredis.Redis:
    """Get the token-management Redis connection (DB 1)."""
    if _token_pool is None:
        raise RuntimeError("Token Redis not initialized. Call init_redis() first.")
    return _token_pool


# ===== Customer Context Store =====

async def get_context(customer_id: int) -> dict | None:
    """Retrieve the shared cross-agent context for a customer."""
    r = get_redis()
    data = await r.get(f"ctx:customer:{customer_id}")
    if data:
        return json.loads(data)
    return None


async def set_context(customer_id: int, data: dict, ttl: int = 86400) -> None:
    """
    Set/update the shared cross-agent context for a customer.
    TTL defaults to 24 hours.
    """
    r = get_redis()
    await r.set(
        f"ctx:customer:{customer_id}",
        json.dumps(data),
        ex=ttl,
    )


async def update_context(customer_id: int, updates: dict, ttl: int = 86400) -> dict:
    """Merge updates into existing customer context (or create new)."""
    existing = await get_context(customer_id) or {}
    existing.update(updates)
    await set_context(customer_id, existing, ttl)
    return existing


async def delete_context(customer_id: int) -> None:
    """Remove a customer's context from Redis."""
    r = get_redis()
    await r.delete(f"ctx:customer:{customer_id}")


# ===== Event Bus (Pub/Sub) =====

AGENT_EVENTS_CHANNEL = "agent-events"


async def publish_event(event: dict, channel: str = AGENT_EVENTS_CHANNEL) -> None:
    """
    Publish an agent event to the Redis pub/sub channel.
    Event should include: event_type, source_agent, customer_id, payload
    """
    r = get_redis()
    await r.publish(channel, json.dumps(event))


async def subscribe_events(callback, channel: str = AGENT_EVENTS_CHANNEL):
    """
    Subscribe to the agent events channel and invoke callback for each message.
    This is a blocking coroutine — run in a background task.
    """
    r = get_redis()
    pubsub = r.pubsub()
    await pubsub.subscribe(channel)

    async for message in pubsub.listen():
        if message["type"] == "message":
            event = json.loads(message["data"])
            await callback(event)


# ===== Token Store (JWT Blacklist / Rotation) =====

async def blacklist_token(jti: str, ttl: int) -> None:
    """
    Add a JWT token ID to the blacklist.
    TTL should match the token's remaining validity period.
    """
    r = get_token_redis()
    await r.set(f"token:blacklist:{jti}", "1", ex=ttl)


async def is_token_blacklisted(jti: str) -> bool:
    """Check if a JWT token ID has been blacklisted."""
    r = get_token_redis()
    return await r.exists(f"token:blacklist:{jti}") > 0


async def store_refresh_token(user_id: int, jti: str, ttl: int) -> None:
    """Store a refresh token mapping for rotation."""
    r = get_token_redis()
    await r.set(f"token:refresh:{user_id}", jti, ex=ttl)


async def get_active_refresh_token(user_id: int) -> str | None:
    """Get the active refresh token JTI for a user."""
    r = get_token_redis()
    return await r.get(f"token:refresh:{user_id}")


async def revoke_all_tokens(user_id: int) -> None:
    """Revoke all tokens for a user (logout from all devices)."""
    r = get_token_redis()
    await r.delete(f"token:refresh:{user_id}")
