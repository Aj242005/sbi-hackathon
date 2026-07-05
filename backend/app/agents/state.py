"""
Project SANJOG — LangGraph State Definition
Shared state structure used across all agents in the graph.
"""

from typing import Annotated, Literal, Any
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """
    Shared state that flows through the LangGraph supervisor graph.
    All agents read from and write to this state.
    """

    # --- Core Message History ---
    messages: Annotated[list, add_messages]

    # --- Request Context ---
    customer_id: int
    user_role: str  # "admin" or "customer"
    request_type: str  # "voice", "acquisition", "insight", "retention", "general"
    session_id: str | None

    # --- Security Agent Output ---
    security_verdict: str  # "SAFE", "SUSPICIOUS", "BLOCK"
    security_reason: str

    # --- Agent Routing ---
    current_agent: str  # Which agent is currently executing
    next_agent: str | None  # Which agent to route to next (None = done)

    # --- Cross-Agent Context ---
    customer_context: dict  # Shared context from Redis
    events_emitted: list[dict]  # Events published during this request

    # --- Voice Agent Specific ---
    simplify_language: bool  # Plain language mode for accessibility
    pending_action: dict | None  # Action awaiting user confirmation

    # --- Output ---
    final_response: str  # The response to send back to the user
    stream_chunks: list[dict]  # SSE chunks for streaming
