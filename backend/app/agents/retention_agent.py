"""
Project SANJOG — Agent 4: Customer Retention Agent
Churn prediction, inactivity detection, loyalty offers, and RM escalation.
Implements the closed-loop retention workflow.
"""

import json
import logging
from datetime import datetime, timezone, timedelta

from app.services.llm_client import get_llm_client
from sqlalchemy import select, func, and_

from app.config import get_settings
from app.database import async_session_factory
from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.ticket import Ticket
from app.models.churn_score import ChurnScore
from app.agents.state import AgentState
from app.agents.tools.db_tools import get_inactive_customers, get_customer_profile
from app.agents.tools.churn_tools import store_churn_score, log_engagement_event
from app.services.context_store import publish_agent_event

logger = logging.getLogger("sanjog.agents.retention")
settings = get_settings()

RETENTION_SYSTEM_PROMPT = """You are the Customer Retention Agent for SBI. Your mission is to identify customers at risk of churning and trigger proactive retention actions.

You analyze:
1. Login inactivity (>45 days = warning, >60 days = critical)
2. Declining transaction frequency
3. Open support tickets (especially unresolved ones)
4. Previous churn scores and whether retention actions worked

When you identify a high-risk customer, you trigger:
- Win-back offers (sent to Acquisition Agent)
- Proactive outreach (sent to Voice Agent)
- RM escalation (if 2+ automated attempts failed)

You produce a churn risk assessment with:
- score: 0.0 to 1.0
- risk_level: low, medium, high, critical
- recommended actions
- reasoning for the score

Always explain your reasoning. This helps the admin dashboard users understand why a customer was flagged.
"""

CHURN_ANALYSIS_PROMPT = """Analyze the following customer data and provide a churn risk assessment.

Customer Profile:
{profile}

Transaction Activity:
{transaction_info}

Open Tickets:
{tickets}

Previous Churn Scores:
{previous_scores}

Provide your assessment as a JSON object:
{{
    "score": <float 0.0 to 1.0>,
    "risk_level": "<low|medium|high|critical>",
    "key_factors": ["<factor 1>", "<factor 2>", ...],
    "recommended_actions": ["<action 1>", "<action 2>", ...],
    "reasoning": "<2-3 sentence explanation>"
}}
"""


async def run_retention_agent(state: AgentState) -> AgentState:
    """
    Retention Agent — analyzes churn risk and triggers retention actions.
    """
    messages = state.get("messages", [])
    customer_id = state.get("customer_id")
    events_emitted = state.get("events_emitted", [])

    try:
        client = get_llm_client()

        gemini_contents = [
            {"role": "user", "parts": [{"text": RETENTION_SYSTEM_PROMPT}]},
            {"role": "model", "parts": [{"text": "I understand. I'm the Retention Agent, ready to analyze churn risk and trigger retention workflows."}]},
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
            "current_agent": "retention_agent",
            "final_response": agent_response,
            "events_emitted": events_emitted,
        }

    except Exception as e:
        logger.error(f"Retention agent error: {e}")
        return {
            **state,
            "current_agent": "retention_agent",
            "final_response": f"Error in retention analysis: {str(e)}",
            "events_emitted": events_emitted,
        }


async def analyze_customer_churn(customer_id: int) -> dict:
    """
    Full churn analysis pipeline for a single customer:
    1. Gather customer data (profile, transactions, tickets, history)
    2. Rule-based pre-scoring
    3. LLM reasoning over the data
    4. Store churn score
    5. Trigger downstream actions based on risk level
    """
    now = datetime.utcnow()

    async with async_session_factory() as session:
        # Get customer
        cust_result = await session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        customer = cust_result.scalar_one_or_none()
        if not customer:
            return {"error": f"Customer {customer_id} not found"}

        # Calculate days since login
        last_login = customer.last_login if customer.last_login else None
        days_since_login = (now - last_login).days if last_login else 999

        # Get recent transaction count (last 30 days)
        thirty_days_ago = now - timedelta(days=30)
        txn_result = await session.execute(
            select(func.count(Transaction.id))
            .where(and_(
                Transaction.customer_id == customer_id,
                Transaction.txn_date >= thirty_days_ago,
            ))
        )
        recent_txn_count = txn_result.scalar() or 0

        # Get open tickets
        ticket_result = await session.execute(
            select(Ticket)
            .where(and_(
                Ticket.customer_id == customer_id,
                Ticket.status != "resolved",
            ))
        )
        open_tickets = ticket_result.scalars().all()

        # Get previous churn scores
        prev_result = await session.execute(
            select(ChurnScore)
            .where(ChurnScore.customer_id == customer_id)
            .order_by(ChurnScore.created_at.desc())
            .limit(3)
        )
        previous_scores = prev_result.scalars().all()

    # --- Rule-based pre-score ---
    rule_score = 0.0

    # Inactivity factor (biggest weight)
    if days_since_login > 90:
        rule_score += 0.4
    elif days_since_login > 60:
        rule_score += 0.3
    elif days_since_login > 45:
        rule_score += 0.2
    elif days_since_login > 30:
        rule_score += 0.1

    # Transaction frequency decline
    if recent_txn_count == 0:
        rule_score += 0.25
    elif recent_txn_count < 3:
        rule_score += 0.15
    elif recent_txn_count < 5:
        rule_score += 0.05

    # Open tickets (unresolved issues)
    if len(open_tickets) > 0:
        rule_score += 0.15
    if any(t.suppress_promotions for t in open_tickets):
        rule_score += 0.1

    # Previous failed retention
    prev_attempts = sum(1 for s in previous_scores if s.triggered_action and not s.re_engagement_tracked)
    if prev_attempts >= 2:
        rule_score += 0.1  # Needs RM escalation

    rule_score = min(rule_score, 0.95)

    # --- LLM reasoning ---
    try:
        llm_analysis = await _llm_churn_analysis(
            customer=customer,
            days_since_login=days_since_login,
            recent_txn_count=recent_txn_count,
            open_tickets=open_tickets,
            previous_scores=previous_scores,
        )
        # Blend rule-based and LLM scores
        final_score = round((rule_score * 0.6 + llm_analysis.get("score", rule_score) * 0.4), 2)
    except Exception as e:
        logger.warning(f"LLM churn analysis failed, using rule-based score: {e}")
        final_score = round(rule_score, 2)
        llm_analysis = {
            "key_factors": [f"Inactive {days_since_login} days", f"{recent_txn_count} recent transactions"],
            "recommended_actions": [],
            "reasoning": "Rule-based assessment (LLM unavailable)",
        }

    # Determine risk level
    if final_score >= 0.75:
        risk_level = "critical"
    elif final_score >= 0.55:
        risk_level = "high"
    elif final_score >= 0.35:
        risk_level = "medium"
    else:
        risk_level = "low"

    # --- Determine action ---
    triggered_action = None
    if risk_level in ("high", "critical"):
        if prev_attempts >= 2:
            triggered_action = "rm_escalation"
        elif prev_attempts >= 1:
            triggered_action = "proactive_outreach"
        else:
            triggered_action = "win_back_offer"

    # Store churn score
    await store_churn_score.ainvoke({
        "customer_id": customer_id,
        "score": final_score,
        "risk_level": risk_level,
        "triggered_action": triggered_action,
    })

    # --- Trigger downstream events ---
    if triggered_action == "win_back_offer":
        await publish_agent_event(
            customer_id=customer_id,
            source_agent="retention_agent",
            event_type="churn_risk_detected",
            payload={
                "action": "generate_win_back_offer",
                "churn_score": final_score,
                "risk_level": risk_level,
            },
        )

    elif triggered_action == "proactive_outreach":
        await publish_agent_event(
            customer_id=customer_id,
            source_agent="retention_agent",
            event_type="churn_risk_detected",
            payload={
                "action": "proactive_outreach",
                "churn_score": final_score,
                "risk_level": risk_level,
            },
        )

    elif triggered_action == "rm_escalation":
        await publish_agent_event(
            customer_id=customer_id,
            source_agent="retention_agent",
            event_type="rm_escalation_requested",
            payload={
                "churn_score": final_score,
                "risk_level": risk_level,
                "previous_attempts": prev_attempts,
                "reason": "Automated retention attempts exhausted",
            },
        )

    # Log engagement event
    await log_engagement_event.ainvoke({
        "customer_id": customer_id,
        "agent_source": "retention_agent",
        "event_type": "churn_risk_detected",
        "payload": {
            "score": final_score,
            "risk_level": risk_level,
            "triggered_action": triggered_action,
            "key_factors": llm_analysis.get("key_factors", []),
        },
    })

    return {
        "customer_id": customer_id,
        "churn_score": final_score,
        "risk_level": risk_level,
        "triggered_action": triggered_action,
        "key_factors": llm_analysis.get("key_factors", []),
        "recommended_actions": llm_analysis.get("recommended_actions", []),
        "reasoning": llm_analysis.get("reasoning", ""),
        "days_since_login": days_since_login,
        "recent_txn_count": recent_txn_count,
        "open_tickets": len(open_tickets),
    }


async def run_churn_scan() -> list[dict]:
    """
    Run a full churn scan across all inactive customers.
    This would typically be triggered by a cron job or admin action.
    """
    inactive_result = await get_inactive_customers.ainvoke({"days_threshold": 45})
    results = []

    for customer_data in inactive_result.get("customers", []):
        analysis = await analyze_customer_churn(customer_data["id"])
        results.append(analysis)

    logger.info(f"Churn scan complete: {len(results)} customers analyzed")
    return results


async def _llm_churn_analysis(
    customer: Customer,
    days_since_login: int,
    recent_txn_count: int,
    open_tickets: list,
    previous_scores: list,
) -> dict:
    """Use Gemini to reason over customer data for churn analysis."""
    client = get_llm_client()

    profile_info = {
        "name": customer.name,
        "location": customer.location,
        "income_band": customer.income_band,
        "credit_score": customer.credit_score,
        "balance": customer.account_balance,
        "days_since_login": days_since_login,
    }

    ticket_info = [
        {"id": t.id, "status": t.status, "description": t.description[:100] if t.description else ""}
        for t in open_tickets
    ]

    prev_score_info = [
        {
            "score": s.score,
            "risk_level": s.risk_level,
            "triggered_action": s.triggered_action,
            "re_engaged": s.re_engagement_tracked,
        }
        for s in previous_scores
    ]

    prompt = CHURN_ANALYSIS_PROMPT.format(
        profile=json.dumps(profile_info, indent=2),
        transaction_info=f"Recent transactions (last 30 days): {recent_txn_count}",
        tickets=json.dumps(ticket_info, indent=2),
        previous_scores=json.dumps(prev_score_info, indent=2),
    )

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={
            "temperature": 0.1,
            "max_output_tokens": 500,
        },
    )

    text = response.text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0]

    return json.loads(text)
