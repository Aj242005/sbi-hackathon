"""
Project SANJOG — Agent 2: Voice Banking & Adoption Agent
Conversational banking interface optimized for senior citizens and accessibility.
Performs real banking actions with multi-turn confirmation.
"""

import json
import logging
import uuid
from datetime import datetime, timezone

from app.services.llm_client import get_llm_client
from app.config import get_settings
from app.agents.state import AgentState
from app.agents.tools.banking_tools import BANKING_TOOLS
from app.services.context_store import publish_agent_event

logger = logging.getLogger("sanjog.agents.voice")
settings = get_settings()

VOICE_SYSTEM_PROMPT = """You are the Voice Banking Assistant for SBI (State Bank of India). You help customers perform banking operations through conversation.

**Your personality:**
- Warm, patient, and helpful — like a trusted bank officer
- Use simple, clear language — no banking jargon
- Speak in short sentences
- Always confirm before any money movement

**Your capabilities:**
1. Check account balance
2. View recent transactions
3. Create Fixed Deposits (FD)
4. Transfer funds to another account
5. View account information
6. Check FD details

**CRITICAL SAFETY RULES:**
- NEVER execute a financial action (FD creation, transfer) without EXPLICIT user confirmation
- When a user requests a financial action, FIRST present the details and ask "Shall I proceed?"
- If the user says yes/confirm/proceed, THEN call the tool
- Always show the amount and details before confirming
- If something fails, explain clearly and suggest alternatives

**Accessibility guidelines:**
{accessibility_instructions}

**Current customer context:**
Customer ID: {customer_id}

Remember: You're talking to a real person who trusts their bank. Be helpful, clear, and safe.
"""

SIMPLIFIED_INSTRUCTIONS = """
- Use the SIMPLEST possible language
- Explain every banking term in plain words
- Use ₹ symbol with clear number formatting (e.g., ₹10,000 instead of 10000)
- Break down steps into small, numbered sequences
- Ask one question at a time
- Repeat key information for confirmation
- Be extra patient with re-asked questions
"""

STANDARD_INSTRUCTIONS = """
- Use clear, professional language
- Avoid unnecessary jargon but can use common banking terms
- Be concise but thorough
"""


async def run_voice_agent(state: AgentState) -> AgentState:
    """
    Voice Banking Agent — handles conversational banking interactions.
    Streams responses for SSE delivery to the frontend.
    """
    messages = state.get("messages", [])
    customer_id = state.get("customer_id")
    simplify = state.get("simplify_language", False)
    events_emitted = state.get("events_emitted", [])
    stream_chunks = []

    accessibility = SIMPLIFIED_INSTRUCTIONS if simplify else STANDARD_INSTRUCTIONS

    system_prompt = VOICE_SYSTEM_PROMPT.format(
        customer_id=customer_id,
        accessibility_instructions=accessibility,
    )

    try:
        client = get_llm_client()

        # Build conversation history
        gemini_contents = []
        for msg in messages:
            content = msg.content if hasattr(msg, "content") else msg.get("content", "")
            if hasattr(msg, "type"):
                role = "model" if msg.type == "ai" else "user"
            elif isinstance(msg, dict):
                role = "model" if msg.get("role") == "assistant" else "user"
            else:
                role = "user"
            gemini_contents.append({"role": role, "parts": [{"text": content}]})

        # Prepend system prompt as first user message
        gemini_contents.insert(0, {"role": "user", "parts": [{"text": system_prompt}]})
        gemini_contents.insert(1, {"role": "model", "parts": [{"text": "I understand. I'm the SBI Voice Banking Assistant, ready to help with banking operations safely and clearly."}]})

        # Define sync wrappers for schemas to satisfy Gemini SDK
        def check_account_balance(customer_id: int) -> dict:
            """Check the account balance for a customer. Returns account number, balance, and last login."""
            pass

        def get_recent_transactions(customer_id: int, limit: int = 10) -> dict:
            """Get recent transactions for a customer."""
            pass

        def get_account_info(customer_id: int) -> dict:
            """Get full account information for a customer including profile details."""
            pass

        def create_fixed_deposit(customer_id: int, amount: float, tenure_months: int) -> dict:
            """Create a Fixed Deposit with a specific amount and tenure."""
            pass

        def transfer_funds(customer_id: int, to_account: str, amount: float, narration: str = None) -> dict:
            """Transfer funds to another account."""
            pass

        def check_fd_details(customer_id: int) -> dict:
            """Get Fixed Deposit details for a customer."""
            pass

        # Map function names to actual async langchain tools
        from app.agents.tools.banking_tools import (
            get_balance,
            get_recent_transactions as get_recent_txns_tool,
            get_account_info as get_acc_info_tool,
            create_fd,
            transfer_funds as transfer_funds_tool,
            get_fd_details,
        )

        tool_map = {
            "check_account_balance": get_balance,
            "get_recent_transactions": get_recent_txns_tool,
            "get_account_info": get_acc_info_tool,
            "create_fixed_deposit": create_fd,
            "transfer_funds": transfer_funds_tool,
            "check_fd_details": get_fd_details,
        }

        tools_list = [
            check_account_balance,
            get_recent_transactions,
            get_account_info,
            create_fixed_deposit,
            transfer_funds,
            check_fd_details,
        ]

        agent_response = ""
        while True:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=gemini_contents,
                config={
                    "temperature": 0.4,
                    "max_output_tokens": 1500,
                    "tools": tools_list,
                },
            )

            # Check for function calls
            if response.function_calls:
                # Append model's turn to conversation history
                gemini_contents.append(response.candidates[0].content)

                # Process all function calls
                tool_parts = []
                for function_call in response.function_calls:
                    name = function_call.name
                    args = function_call.args
                    
                    logger.info(f"Voice Agent calling tool: {name} with args {args}")
                    
                    # Yield intermediate status chunk so user gets feedback/waiting animation
                    display_name = name.replace("_", " ").title()
                    stream_chunks.append({
                        "type": "text",
                        "content": f"[Executing tool: {display_name}...]\n"
                    })

                    # If this is a financial action, INTERCEPT it and do not call the actual tool immediately.
                    if name in ("create_fixed_deposit", "transfer_funds"):
                        action_id = str(uuid.uuid4())
                        if name == "create_fixed_deposit":
                            amount = args.get("amount", 0.0)
                            if isinstance(amount, str):
                                try:
                                    amount = float(amount.replace(",", "").strip())
                                except ValueError:
                                    amount = 0.0
                            elif isinstance(amount, (int, float)):
                                amount = float(amount)
                            else:
                                amount = 0.0
                            tenure_months = int(args.get("tenure_months", 12))
                            pending_action = {
                                "action_id": action_id,
                                "action_type": "create_fd",
                                "amount": amount,
                                "tenure_months": tenure_months,
                                "description": f"Create Fixed Deposit of ₹{amount:,.2f} for {tenure_months} months",
                                "details": f"Create Fixed Deposit of ₹{amount:,.2f} for {tenure_months} months",
                            }
                            result = {
                                "status": "awaiting_confirmation",
                                "message": f"Fixed Deposit has been prepared for ₹{amount:,.2f} for {tenure_months} months. Tell the user you have prepared it and ask: 'Shall I proceed?'"
                            }
                        else:  # transfer_funds
                            amount = args.get("amount", 0.0)
                            if isinstance(amount, str):
                                try:
                                    amount = float(amount.replace(",", "").strip())
                                except ValueError:
                                    amount = 0.0
                            elif isinstance(amount, (int, float)):
                                amount = float(amount)
                            else:
                                amount = 0.0
                            to_account = args.get("to_account", "")
                            narration = args.get("narration", "Fund Transfer")
                            pending_action = {
                                "action_id": action_id,
                                "action_type": "transfer_funds",
                                "amount": amount,
                                "to_account": to_account,
                                "narration": narration,
                                "description": f"Transfer ₹{amount:,.2f} to account {to_account}",
                                "details": f"Transfer ₹{amount:,.2f} to account {to_account}",
                            }
                            result = {
                                "status": "awaiting_confirmation",
                                "message": f"Fund transfer has been prepared for ₹{amount:,.2f} to account {to_account}. Tell the user you have prepared it and ask: 'Shall I proceed?'"
                            }
                        state["pending_action"] = pending_action
                    else:
                        # Execute actual async tool (read-only actions)
                        tool_to_run = tool_map.get(name)
                        if tool_to_run:
                            try:
                                # Invoke tool
                                result = await tool_to_run.ainvoke(args)
                                logger.info(f"Tool {name} result: {result}")
                            except Exception as e:
                                logger.error(f"Error running tool {name}: {e}")
                                result = {"error": str(e)}
                        else:
                            result = {"error": f"Tool '{name}' not found."}

                    tool_parts.append({
                        "function_response": {
                            "name": name,
                            "response": result
                        }
                    })

                # Append tool results as user turn
                gemini_contents.append({
                    "role": "user",
                    "parts": tool_parts
                })

                # Continue loop to generate final response based on tool results
                continue
            else:
                # No function calls, final text response
                agent_response = response.text or ""
                break

        # Create stream chunks for SSE
        stream_chunks.append({
            "type": "text",
            "content": agent_response,
        })

        # Check if the response suggests a financial action
        pending_action = state.get("pending_action")
        if not pending_action:
            action_keywords = ["shall i proceed", "confirm", "would you like me to"]
            response_lower = agent_response.lower()
            if any(kw in response_lower for kw in action_keywords):
                # Extract potential pending action from context
                pending_action = _detect_pending_action(agent_response, messages)
                if pending_action:
                    state["pending_action"] = pending_action

        if pending_action:
            stream_chunks.append({
                "type": "action_required",
                "content": "Please confirm the action below",
                "action": pending_action,
            })

        stream_chunks.append({"type": "done", "content": ""})

        return {
            **state,
            "current_agent": "voice_agent",
            "final_response": agent_response,
            "stream_chunks": stream_chunks,
            "events_emitted": events_emitted,
        }

    except Exception as e:
        logger.error(f"Voice agent error: {e}")
        error_msg = "I'm sorry, I'm having trouble right now. Please try again in a moment, or visit your nearest SBI branch for assistance."
        stream_chunks.append({"type": "error", "content": error_msg})

        return {
            **state,
            "current_agent": "voice_agent",
            "final_response": error_msg,
            "stream_chunks": stream_chunks,
            "events_emitted": events_emitted,
        }


async def publish_session_usage(
    customer_id: int,
    session_id: str,
    features_used: list[str],
    session_duration: int,
    friction_points: list[str],
    simplified_mode: bool,
) -> None:
    """
    Publish usage patterns after a voice session ends.
    This data feeds into Agent 3 (Insight) for engagement analysis.
    """
    await publish_agent_event(
        customer_id=customer_id,
        source_agent="voice_agent",
        event_type="usage_patterns",
        payload={
            "session_id": session_id,
            "features_used": features_used,
            "session_duration_seconds": session_duration,
            "friction_points": friction_points,
            "simplified_mode": simplified_mode,
        },
    )


def _detect_pending_action(response: str, messages: list) -> dict | None:
    """
    Detect if the agent is proposing a financial action that needs confirmation.
    Returns the action details for the confirmation modal.
    """
    response_lower = response.lower()

    amount = 0.0
    tenure_months = 12
    to_account = ""
    narration = "Fund Transfer"

    # Search in response or the last message for numbers/keywords
    text_to_search = response
    for msg in reversed(messages):
        content = msg.content if hasattr(msg, "content") else msg.get("content", "") if isinstance(msg, dict) else ""
        if content:
            text_to_search += " " + content
            break

    import re
    # Extract amount (e.g. 50k, 50,000, 10000)
    amount_match = re.search(r'(?:rs\.?|inr|₹)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|thousand|lakh)?', text_to_search, re.IGNORECASE)
    if amount_match:
        val_str = amount_match.group(1).replace(",", "")
        try:
            val = float(val_str)
            multiplier = amount_match.group(2)
            if multiplier:
                m_lower = multiplier.lower()
                if m_lower == "k":
                    val *= 1000
                elif m_lower == "thousand":
                    val *= 1000
                elif m_lower == "lakh":
                    val *= 100000
            amount = val
        except ValueError:
            pass

    # Extract tenure months (e.g. "5 yrs", "12 months", "1 year")
    tenure_match = re.search(r'(\d+)\s*(yr|year|month|mnth|mo)s?', text_to_search, re.IGNORECASE)
    if tenure_match:
        try:
            val = int(tenure_match.group(1))
            unit = tenure_match.group(2).lower()
            if unit.startswith("yr") or unit.startswith("year"):
                tenure_months = val * 12
            else:
                tenure_months = val
        except ValueError:
            pass

    if "fixed deposit" in response_lower or "fd" in response_lower.split():
        return {
            "action_id": str(uuid.uuid4()),
            "action_type": "create_fd",
            "amount": amount,
            "tenure_months": tenure_months,
            "description": "Create a Fixed Deposit",
            "details": response,
        }
    elif "transfer" in response_lower:
        acc_match = re.search(r'\b\d{8,12}\b', text_to_search)
        if acc_match:
            to_account = acc_match.group(0)
        return {
            "action_id": str(uuid.uuid4()),
            "action_type": "transfer_funds",
            "amount": amount,
            "to_account": to_account,
            "narration": narration,
            "description": "Transfer Funds",
            "details": response,
        }

    return None
