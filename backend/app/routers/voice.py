"""
Project SANJOG — Voice Banking Router
Pillar 2: SSE-streamed conversational banking interface.
All endpoints require customer role (or admin for testing).
"""

import json
import uuid
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.auth.dependencies import require_any_role, get_current_user
from app.schemas.auth import TokenPayload
from app.schemas.voice import (
    VoiceSessionRequest,
    VoiceSessionResponse,
    VoiceMessageRequest,
    ConfirmActionRequest,
)
from app.agents.orchestrator import orchestrator
from app.agents.tools.banking_tools import create_fd, transfer_funds

logger = logging.getLogger("sanjog.routers.voice")

router = APIRouter()

# In-memory session store (for hackathon; production would use Redis)
_sessions: dict[str, dict] = {}


@router.post("/session", response_model=VoiceSessionResponse)
async def start_session(
    request: VoiceSessionRequest,
    user: TokenPayload = Depends(require_any_role),
):
    """Start a new voice/chat banking session."""
    # Verify the user is accessing their own data (or admin)
    if user.role == "customer" and user.sub != request.customer_id:
        raise HTTPException(status_code=403, detail="Cannot create session for another customer")

    session_id = str(uuid.uuid4())
    _sessions[session_id] = {
        "customer_id": request.customer_id,
        "simplify": request.simplify,
        "language": request.language,
        "conversation_history": [],
        "features_used": [],
        "started_at": datetime.now(timezone.utc),
        "pending_actions": {},
    }

    logger.info(f"Voice session started: {session_id} for customer {request.customer_id}")

    return VoiceSessionResponse(
        session_id=session_id,
        customer_id=request.customer_id,
        created_at=datetime.now(timezone.utc),
        message="Namaste! I'm your SBI banking assistant. How can I help you today?",
    )


@router.post("/message")
async def voice_message(
    request: VoiceMessageRequest,
    user: TokenPayload = Depends(require_any_role),
):
    """
    Send a message in an active session.
    Returns SSE-streamed response from the Voice Agent.
    """
    # Validate session
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Please start a new session.")

    logger.info(f"Incoming message: '{request.message}' for session: {request.session_id}")
    history = session.get("conversation_history", [])
    logger.info(f"Current history length: {len(history)}")
    for idx, msg in enumerate(history):
        logger.info(f"  History[{idx}]: type={getattr(msg, 'type', 'unknown')}, content='{getattr(msg, 'content', '')}'")

    if user.role == "customer" and user.sub != request.customer_id:
        raise HTTPException(status_code=403, detail="Cannot access another customer's session")

    async def event_stream():
        """SSE event stream generator."""
        try:
            async for chunk in orchestrator.stream_request(
                message=request.message,
                customer_id=request.customer_id,
                user_role=user.role,
                request_type="voice",
                session_id=request.session_id,
                simplify=request.simplify or session.get("simplify", False),
                conversation_history=session.get("conversation_history", []),
            ):
                yield f"data: {json.dumps(chunk)}\n\n"

                # If there's a pending action, store it in the session
                if chunk.get("type") == "action_required" and chunk.get("action"):
                    action = chunk["action"]
                    session["pending_actions"][action["action_id"]] = action

        except Exception as e:
            logger.error(f"SSE stream error: {e}")
            error_chunk = {"type": "error", "content": "An error occurred. Please try again."}
            yield f"data: {json.dumps(error_chunk)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@router.post("/confirm-action")
async def confirm_action(
    request: ConfirmActionRequest,
    user: TokenPayload = Depends(require_any_role),
):
    """
    Confirm or reject a pending banking action.
    This is the safety gate — financial actions only execute after explicit confirmation.
    """
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if user.role == "customer" and user.sub != request.customer_id:
        raise HTTPException(status_code=403, detail="Unauthorized")

    # Get the pending action
    action = session.get("pending_actions", {}).get(request.action_id)
    if not action:
        raise HTTPException(status_code=404, detail="Pending action not found")

    if not request.confirmed:
        # User rejected the action
        del session["pending_actions"][request.action_id]
        return {
            "status": "cancelled",
            "message": "Action cancelled. Is there anything else I can help with?",
        }

    # Execute the confirmed action
    action_type = action.get("action_type")
    result = None

    try:
        if action_type == "create_fd":
            result = await create_fd.ainvoke({
                "customer_id": request.customer_id,
                "amount": action.get("amount", 0),
                "tenure_months": action.get("tenure_months", 12),
            })
            session["features_used"].append("fd_creation")

        elif action_type == "transfer_funds":
            result = await transfer_funds.ainvoke({
                "from_customer_id": request.customer_id,
                "to_account_number": action.get("to_account", ""),
                "amount": action.get("amount", 0),
                "narration": action.get("narration", "Fund Transfer"),
            })
            session["features_used"].append("fund_transfer")

        else:
            raise HTTPException(status_code=400, detail=f"Unknown action type: {action_type}")

    except Exception as e:
        logger.error(f"Action execution error: {e}")
        return {
            "status": "error",
            "message": f"Sorry, the action could not be completed: {str(e)}",
        }

    # Clean up pending action
    del session["pending_actions"][request.action_id]

    return {
        "status": "success",
        "result": result,
        "message": result.get("message", "Action completed successfully") if isinstance(result, dict) else "Action completed",
    }


@router.delete("/session/{session_id}")
async def end_session(
    session_id: str,
    user: TokenPayload = Depends(require_any_role),
):
    """End a voice/chat session and publish usage patterns."""
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Calculate session duration
    started = session.get("started_at", datetime.now(timezone.utc))
    duration = int((datetime.now(timezone.utc) - started).total_seconds())

    # Publish usage patterns for Agent 3
    from app.agents.voice_agent import publish_session_usage
    await publish_session_usage(
        customer_id=session["customer_id"],
        session_id=session_id,
        features_used=session.get("features_used", []),
        session_duration=duration,
        friction_points=[],
        simplified_mode=session.get("simplify", False),
    )

    # Clean up
    del _sessions[session_id]

    logger.info(f"Voice session ended: {session_id}, duration: {duration}s")

    return {
        "status": "success",
        "message": "Session ended. Thank you for banking with SBI!",
        "duration_seconds": duration,
    }
