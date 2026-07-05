"""
Project SANJOG — Agent 3: Customer Insight & Sales Agent
Analyzes surveys, performs sentiment analysis, detects upsell signals,
and manages the feedback → ticket → suppression workflow.
"""

import json
import logging
from datetime import datetime, timezone

from app.services.llm_client import get_llm_client
from sqlalchemy import select

from app.config import get_settings
from app.database import async_session_factory
from app.models.survey import Survey
from app.models.ticket import Ticket
from app.agents.state import AgentState
from app.agents.tools.survey_tools import (
    store_survey_analysis,
    create_support_ticket,
    get_open_tickets,
)
from app.agents.tools.churn_tools import log_engagement_event
from app.services.context_store import publish_agent_event

logger = logging.getLogger("sanjog.agents.insight")
settings = get_settings()

SENTIMENT_SYSTEM_PROMPT = """You are a sentiment analysis expert for a banking context. Analyze the following customer feedback and extract:

1. **sentiment**: "positive", "neutral", or "negative"
2. **reason_extracted**: A concise 1-2 sentence summary of the key issue or praise
3. **satisfaction_score**: Float 0.0 to 1.0 (0 = very dissatisfied, 1 = very satisfied)
4. **engagement_score**: Float 0.0 to 1.0 based on how engaged/active the customer seems
5. **upsell_signal**: Boolean — is there an opportunity to offer a product?
6. **upsell_product_hint**: If upsell_signal is true, what product might interest them?

Rating: {rating}/5
Feedback: "{feedback}"

Respond with ONLY a JSON object, no other text.
"""

INSIGHT_SYSTEM_PROMPT = """You are the Customer Insight & Sales Agent for SBI. You analyze customer feedback, survey data, and engagement patterns to:

1. Perform sentiment analysis on customer feedback
2. Auto-create support tickets for dissatisfied customers
3. Set promotion suppression flags so unhappy customers aren't bombarded with offers
4. Detect upsell opportunities from positive interactions
5. Generate engagement insights for the admin dashboard

When processing a negative survey (rating 1-2):
- Create a support ticket immediately
- Set suppress_promotions=True on the ticket
- Log an engagement event for the audit trail

When processing a positive survey with upsell signal:
- Publish the upsell signal for the Acquisition Agent

Always be thorough in your analysis and log all actions.
"""


async def run_insight_agent(state: AgentState) -> AgentState:
    """
    Insight Agent — processes surveys, analyzes sentiment, manages tickets.
    """
    messages = state.get("messages", [])
    customer_id = state.get("customer_id")
    events_emitted = state.get("events_emitted", [])

    try:
        client = get_llm_client()

        # Build context
        gemini_contents = [
            {"role": "user", "parts": [{"text": INSIGHT_SYSTEM_PROMPT}]},
            {"role": "model", "parts": [{"text": "I understand. I'm ready to analyze customer feedback and manage the insight workflow."}]},
        ]

        for msg in messages:
            content = msg.content if hasattr(msg, "content") else msg.get("content", "")
            if hasattr(msg, "type"):
                role = "model" if msg.type == "ai" else "user"
            elif isinstance(msg, dict):
                role = "model" if msg.get("role") == "assistant" else "user"
            else:
                role = "user"
            gemini_contents.append({"role": role, "parts": [{"text": content}]})

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=gemini_contents,
            config={
                "temperature": 0.2,
                "max_output_tokens": 2000,
            },
        )

        agent_response = response.text

        return {
            **state,
            "current_agent": "insight_agent",
            "final_response": agent_response,
            "events_emitted": events_emitted,
        }

    except Exception as e:
        logger.error(f"Insight agent error: {e}")
        return {
            **state,
            "current_agent": "insight_agent",
            "final_response": f"Error analyzing insight data: {str(e)}",
            "events_emitted": events_emitted,
        }


async def analyze_survey(survey_id: int) -> dict:
    """
    Full survey analysis pipeline:
    1. Fetch survey from DB
    2. Run sentiment analysis via Gemini
    3. Update survey with AI analysis
    4. If negative → create ticket + suppress promotions
    5. If upsell signal → publish event
    6. Log engagement event
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Survey).where(Survey.id == survey_id)
        )
        survey = result.scalar_one_or_none()

        if not survey:
            return {"error": f"Survey {survey_id} not found"}

    # Run sentiment analysis
    analysis = await _analyze_sentiment(survey.rating, survey.feedback_text or "")

    # Store analysis on the survey
    await store_survey_analysis.ainvoke({
        "survey_id": survey_id,
        "sentiment": analysis["sentiment"],
        "reason_extracted": analysis["reason_extracted"],
    })

    result = {
        "survey_id": survey_id,
        "customer_id": survey.customer_id,
        "analysis": analysis,
        "ticket_created": False,
        "promotions_suppressed": False,
    }

    # If negative sentiment → create ticket + suppress
    if survey.rating <= 2 or analysis["sentiment"] == "negative":
        ticket_result = await create_support_ticket.ainvoke({
            "customer_id": survey.customer_id,
            "source_survey_id": survey_id,
            "description": f"Auto-created from survey #{survey_id} (rating: {survey.rating}/5): {analysis['reason_extracted']}",
            "suppress_promotions": True,
        })
        result["ticket_created"] = True
        result["ticket_id"] = ticket_result.get("ticket_id")
        result["promotions_suppressed"] = True

    # Log engagement event
    await log_engagement_event.ainvoke({
        "customer_id": survey.customer_id,
        "agent_source": "insight_agent",
        "event_type": "satisfaction_update",
        "payload": {
            "survey_id": survey_id,
            "satisfaction_score": analysis.get("satisfaction_score", 0.5),
            "engagement_score": analysis.get("engagement_score", 0.5),
            "upsell_signal": analysis.get("upsell_signal", False),
            "sentiment": analysis["sentiment"],
        },
    })

    # Publish to context store
    await publish_agent_event(
        customer_id=survey.customer_id,
        source_agent="insight_agent",
        event_type="satisfaction_update",
        payload={
            "satisfaction_score": analysis.get("satisfaction_score", 0.5),
            "engagement_score": analysis.get("engagement_score", 0.5),
            "upsell_signal": analysis.get("upsell_signal", False),
        },
    )

    # If upsell signal → notify acquisition agent
    if analysis.get("upsell_signal"):
        await publish_agent_event(
            customer_id=survey.customer_id,
            source_agent="insight_agent",
            event_type="upsell_signal",
            payload={
                "product_hint": analysis.get("upsell_product_hint", ""),
                "satisfaction_score": analysis.get("satisfaction_score", 0.5),
            },
        )

    return result


async def _analyze_sentiment(rating: int, feedback: str) -> dict:
    """Run Gemini Flash sentiment analysis on survey feedback."""
    try:
        client = get_llm_client()

        prompt = SENTIMENT_SYSTEM_PROMPT.format(
            rating=rating,
            feedback=feedback,
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={
                "temperature": 0.1,
                "max_output_tokens": 300,
            },
        )

        text = response.text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        return json.loads(text)

    except Exception as e:
        logger.error(f"Sentiment analysis failed: {e}")
        # Fallback based on rating
        if rating <= 2:
            sentiment = "negative"
        elif rating >= 4:
            sentiment = "positive"
        else:
            sentiment = "neutral"

        return {
            "sentiment": sentiment,
            "reason_extracted": feedback[:200] if feedback else "No feedback provided",
            "satisfaction_score": rating / 5.0,
            "engagement_score": 0.5,
            "upsell_signal": rating >= 4,
            "upsell_product_hint": "",
        }
