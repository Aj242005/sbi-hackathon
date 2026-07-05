"""
Project SANJOG — LangGraph Orchestrator
Supervisor pattern that routes requests to the appropriate agent
and manages agent-to-agent handoffs via the event bus.
"""

import json
import logging
import uuid
from typing import Literal

from langchain_core.messages import HumanMessage, AIMessage

from app.agents.state import AgentState
from app.agents.security_agent import run_security_check
from app.agents.acquisition_agent import run_acquisition_agent
from app.agents.voice_agent import run_voice_agent
from app.agents.insight_agent import run_insight_agent
from app.agents.retention_agent import run_retention_agent
from app.services.context_store import get_customer_context

logger = logging.getLogger("sanjog.agents.orchestrator")


class Orchestrator:
    """
    Supervisor/Orchestrator that manages the agent mesh.
    Routes incoming requests to the appropriate agent based on request type.
    Enforces the security gate before every agent invocation.
    """

    async def process_request(
        self,
        message: str,
        customer_id: int,
        user_role: str,
        request_type: str,
        session_id: str | None = None,
        simplify: bool = False,
        conversation_history: list | None = None,
    ) -> dict:
        """
        Main entry point — processes a user request through the agent pipeline.

        Flow:
        1. Build initial state
        2. Run security check
        3. If SAFE → route to appropriate agent
        4. If SUSPICIOUS → require confirmation
        5. If BLOCK → refuse

        Returns the final response dict for the API layer.
        """
        # Build initial state
        messages = conversation_history if conversation_history is not None else []
        messages.append(HumanMessage(content=message))

        # Get shared context from Redis
        customer_context = await get_customer_context(customer_id)

        state: AgentState = {
            "messages": messages,
            "customer_id": customer_id,
            "user_role": user_role,
            "request_type": request_type,
            "session_id": session_id or str(uuid.uuid4()),
            "security_verdict": "PENDING",
            "security_reason": "",
            "current_agent": "orchestrator",
            "next_agent": None,
            "customer_context": customer_context,
            "events_emitted": [],
            "simplify_language": simplify,
            "pending_action": None,
            "final_response": "",
            "stream_chunks": [],
        }

        # --- Step 1: Security Gate ---
        state = await run_security_check(state)

        if state["security_verdict"] == "BLOCK":
            logger.warning(f"Request BLOCKED: customer={customer_id}, reason={state['security_reason']}")
            return {
                "status": "blocked",
                "message": "This request has been blocked for security reasons.",
                "reason": state["security_reason"],
                "agent": "security_agent",
            }

        if state["security_verdict"] == "SUSPICIOUS":
            logger.info(f"Request SUSPICIOUS: customer={customer_id}, reason={state['security_reason']}")
            return {
                "status": "suspicious",
                "message": "This request requires additional verification. Please confirm your identity.",
                "reason": state["security_reason"],
                "agent": "security_agent",
                "requires_confirmation": True,
            }

        # --- Step 2: Route to Agent ---
        state = await self._route_to_agent(state)

        # Update messages history with final response
        final_resp = state.get("final_response", "")
        if final_resp:
            messages.append(AIMessage(content=final_resp))

        # Build response
        response = {
            "status": "success",
            "message": state.get("final_response", ""),
            "agent": state.get("current_agent", "unknown"),
            "events_emitted": state.get("events_emitted", []),
            "stream_chunks": state.get("stream_chunks", []),
        }

        if state.get("pending_action"):
            response["pending_action"] = state["pending_action"]

        return response

    async def _route_to_agent(self, state: AgentState) -> AgentState:
        """Route the request to the appropriate agent based on request_type."""
        request_type = state["request_type"]

        if request_type == "voice":
            state = await run_voice_agent(state)
        elif request_type == "acquisition":
            state = await run_acquisition_agent(state)
        elif request_type == "insight":
            state = await run_insight_agent(state)
        elif request_type == "retention":
            state = await run_retention_agent(state)
        elif request_type == "general":
            # For general queries, use voice agent as default conversational interface
            state = await run_voice_agent(state)
        else:
            state["final_response"] = f"Unknown request type: {request_type}"
            state["current_agent"] = "orchestrator"

        return state

    async def stream_request(
        self,
        message: str,
        customer_id: int,
        user_role: str,
        request_type: str,
        session_id: str | None = None,
        simplify: bool = False,
        conversation_history: list | None = None,
    ):
        """
        Streaming version of process_request — yields SSE chunks.
        Used by the voice/message endpoint.
        """
        # Run the full pipeline
        result = await self.process_request(
            message=message,
            customer_id=customer_id,
            user_role=user_role,
            request_type=request_type,
            session_id=session_id,
            simplify=simplify,
            conversation_history=conversation_history,
        )

        # If there are stream chunks, yield them
        if result.get("stream_chunks"):
            for chunk in result["stream_chunks"]:
                yield chunk
        else:
            # Wrap the response as a stream chunk
            yield {"type": "text", "content": result.get("message", "")}
            yield {"type": "done", "content": ""}


# Singleton orchestrator instance
orchestrator = Orchestrator()
