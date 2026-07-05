"""
Voice banking schemas — session management, message streaming.
"""

from datetime import datetime
from pydantic import BaseModel, Field


class VoiceSessionRequest(BaseModel):
    """Request to start a new voice/chat session."""
    customer_id: int
    simplify: bool = Field(
        default=False,
        description="Enable plain-language mode for senior citizens / accessibility"
    )
    language: str = Field(default="en", description="Preferred language code")


class VoiceSessionResponse(BaseModel):
    """Response after creating a voice session."""
    session_id: str
    customer_id: int
    created_at: datetime
    message: str = "Session started. How can I help you today?"


class VoiceMessageRequest(BaseModel):
    """Send a message in an active voice/chat session."""
    session_id: str
    customer_id: int
    message: str = Field(..., min_length=1, description="User's message (text from speech or typed)")
    simplify: bool = False


class VoiceStreamChunk(BaseModel):
    """A single chunk in the SSE stream from the voice agent."""
    type: str = Field(
        ...,
        description="chunk_type: thinking, text, tool_call, tool_result, action_required, done, error"
    )
    content: str = ""
    tool_name: str | None = None
    tool_args: dict | None = None
    tool_result: dict | None = None
    action: dict | None = Field(
        None,
        description="Pending action requiring user confirmation (e.g., create_fd, transfer)"
    )


class ConfirmActionRequest(BaseModel):
    """Confirm a pending banking action."""
    session_id: str
    customer_id: int
    action_id: str = Field(..., description="ID of the pending action to confirm or reject")
    confirmed: bool = Field(..., description="True to execute, False to cancel")
