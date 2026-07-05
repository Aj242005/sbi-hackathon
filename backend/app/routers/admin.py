"""
Project SANJOG — Admin Router
Pillar 1 (Acquisition) and Pillar 3 (Insight/Retention) admin endpoints.
All endpoints require admin role.
"""

import logging
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import require_admin
from app.schemas.auth import TokenPayload
from app.schemas.offer import GenerateCampaignRequest, CampaignResponse
from app.schemas.survey import SurveySubmitRequest, SurveyAnalysisResult
from app.schemas.ticket import TicketUpdateRequest
from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.offer import Offer
from app.models.survey import Survey
from app.models.ticket import Ticket
from app.models.engagement_event import EngagementEvent
from app.models.churn_score import ChurnScore
from app.agents.orchestrator import orchestrator
from app.agents.insight_agent import analyze_survey
from app.agents.retention_agent import analyze_customer_churn, run_churn_scan

logger = logging.getLogger("sanjog.routers.admin")

router = APIRouter()


# ===== Pillar 1: Acquisition =====

@router.get("/leads")
async def get_leads(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    min_credit_score: int = Query(default=0),
    income_band: str = Query(default=""),
):
    """Get scored leads for the acquisition dashboard."""
    query = select(Customer).where(Customer.role == "customer")

    if min_credit_score:
        query = query.where(Customer.credit_score >= min_credit_score)
    if income_band:
        query = query.where(Customer.income_band == income_band)

    query = query.order_by(Customer.credit_score.desc().nullslast()).limit(limit)

    result = await db.execute(query)
    customers = result.scalars().all()

    leads = []
    for c in customers:
        # Count existing offers
        offer_count = await db.execute(
            select(func.count(Offer.id)).where(Offer.customer_id == c.id)
        )
        existing_offers = offer_count.scalar() or 0

        # Check active tickets
        ticket_count = await db.execute(
            select(func.count(Ticket.id)).where(
                and_(Ticket.customer_id == c.id, Ticket.status != "resolved")
            )
        )
        has_ticket = (ticket_count.scalar() or 0) > 0

        # Simple lead score based on credit score and income
        score = 0.0
        if c.credit_score:
            score += (c.credit_score - 300) / 600 * 0.5
        if c.income_band == "very_high":
            score += 0.3
        elif c.income_band == "high":
            score += 0.2
        elif c.income_band == "medium":
            score += 0.1
        if existing_offers == 0:
            score += 0.2  # No offers yet = fresh lead

        leads.append({
            "customer_id": c.id,
            "customer_name": c.name,
            "email": c.email,
            "location": c.location,
            "income_band": c.income_band,
            "credit_score": c.credit_score,
            "lead_score": round(min(score, 1.0), 2),
            "existing_offers": existing_offers,
            "has_active_ticket": has_ticket,
            "account_balance": c.account_balance,
        })

    # Sort by lead score
    leads.sort(key=lambda x: x["lead_score"], reverse=True)

    return {"total": len(leads), "leads": leads}


@router.post("/campaigns/generate")
async def generate_campaign(
    request: GenerateCampaignRequest,
    user: TokenPayload = Depends(require_admin),
):
    """Trigger the Acquisition Agent to generate offers for a customer segment."""
    # Build the agent request
    message = f"Generate personalized product offers for customers matching: {request.segment_filter}."
    if request.product_focus:
        message += f" Focus on: {request.product_focus}."
    message += f" Process up to {request.max_customers} customers."

    result = await orchestrator.process_request(
        message=message,
        customer_id=0,  # System-level request
        user_role="admin",
        request_type="acquisition",
    )

    return {
        "status": result.get("status"),
        "agent_response": result.get("message"),
        "events": result.get("events_emitted", []),
    }


@router.get("/offers")
async def get_all_offers(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: str = Query(default=""),
    limit: int = Query(default=50),
):
    """Get all offers with optional status filter."""
    query = select(Offer).order_by(Offer.created_at.desc())
    if status:
        query = query.where(Offer.status == status)
    query = query.limit(limit)

    result = await db.execute(query)
    offers = result.scalars().all()

    return {
        "total": len(offers),
        "offers": [
            {
                "id": o.id,
                "customer_id": o.customer_id,
                "product_name": o.product_name,
                "offer_text": o.offer_text,
                "conversion_probability": o.conversion_probability,
                "source_agent": o.source_agent,
                "status": o.status,
                "created_at": str(o.created_at),
            }
            for o in offers
        ],
    }


# ===== Pillar 3: Insight & Retention =====

@router.get("/insights/sentiment-summary")
async def get_sentiment_summary(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=30, description="Number of days to look back"),
):
    """Get aggregated sentiment data for the admin dashboard."""
    cutoff = datetime.utcnow() - timedelta(days=days)

    result = await db.execute(
        select(Survey).where(Survey.created_at >= cutoff).order_by(Survey.created_at.desc())
    )
    surveys = result.scalars().all()

    if not surveys:
        return {
            "total_surveys": 0,
            "average_rating": 0,
            "sentiment_breakdown": {},
            "recent_negative_surveys": [],
        }

    # Aggregate
    sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}
    for s in surveys:
        sentiment = s.sentiment or ("negative" if s.rating <= 2 else "positive" if s.rating >= 4 else "neutral")
        sentiment_counts[sentiment] = sentiment_counts.get(sentiment, 0) + 1

    avg_rating = sum(s.rating for s in surveys) / len(surveys)

    # Recent negative surveys
    negative = [
        {
            "id": s.id,
            "customer_id": s.customer_id,
            "rating": s.rating,
            "feedback": s.feedback_text,
            "reason": s.reason_extracted,
            "created_at": str(s.created_at),
        }
        for s in surveys if s.rating <= 2
    ][:10]

    return {
        "total_surveys": len(surveys),
        "average_rating": round(avg_rating, 2),
        "sentiment_breakdown": sentiment_counts,
        "recent_negative_surveys": negative,
    }


@router.get("/insights/churn-risk")
async def get_churn_risk(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get customers at churn risk."""
    now = datetime.utcnow()

    # Get latest churn score per customer (subquery)
    result = await db.execute(
        select(ChurnScore)
        .order_by(ChurnScore.created_at.desc())
        .limit(50)
    )
    scores = result.scalars().all()

    # Deduplicate by customer_id (keep latest)
    seen = set()
    unique_scores = []
    for s in scores:
        if s.customer_id not in seen:
            seen.add(s.customer_id)
            unique_scores.append(s)

    # Enrich with customer names
    items = []
    for s in unique_scores:
        cust_result = await db.execute(
            select(Customer.name).where(Customer.id == s.customer_id)
        )
        name = cust_result.scalar() or "Unknown"

        # Get days since login
        login_result = await db.execute(
            select(Customer.last_login).where(Customer.id == s.customer_id)
        )
        last_login = login_result.scalar()
        days = (now - last_login).days if last_login else 999

        items.append({
            "customer_id": s.customer_id,
            "customer_name": name,
            "score": s.score,
            "risk_level": s.risk_level,
            "days_since_login": days,
            "triggered_action": s.triggered_action,
            "re_engagement_tracked": s.re_engagement_tracked,
            "last_scored_at": str(s.created_at),
        })

    # Sort by score descending
    items.sort(key=lambda x: x["score"], reverse=True)

    return {
        "total_at_risk": len([i for i in items if i["risk_level"] in ("high", "critical")]),
        "critical_count": len([i for i in items if i["risk_level"] == "critical"]),
        "high_count": len([i for i in items if i["risk_level"] == "high"]),
        "medium_count": len([i for i in items if i["risk_level"] == "medium"]),
        "customers": items,
    }


@router.post("/insights/survey")
async def ingest_survey(
    request: SurveySubmitRequest,
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Ingest a survey response and trigger AI analysis."""
    # Create survey
    survey = Survey(
        customer_id=request.customer_id,
        rating=request.rating,
        feedback_text=request.feedback_text,
        created_at=datetime.utcnow(),
    )
    db.add(survey)
    await db.flush()

    # Trigger AI analysis
    analysis_result = await analyze_survey(survey.id)

    return analysis_result


@router.post("/insights/churn-scan")
async def trigger_churn_scan(
    user: TokenPayload = Depends(require_admin),
):
    """Trigger a full churn risk scan across all inactive customers."""
    results = await run_churn_scan()

    return {
        "status": "success",
        "customers_analyzed": len(results),
        "results": results,
    }


@router.post("/insights/analyze-churn/{customer_id}")
async def analyze_single_churn(
    customer_id: int,
    user: TokenPayload = Depends(require_admin),
):
    """Analyze churn risk for a specific customer."""
    result = await analyze_customer_churn(customer_id)
    return result


@router.get("/tickets")
async def get_tickets(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: str = Query(default=""),
):
    """Get support tickets."""
    query = select(Ticket).order_by(Ticket.created_at.desc())
    if status:
        query = query.where(Ticket.status == status)

    result = await db.execute(query)
    tickets = result.scalars().all()

    items = []
    for t in tickets:
        cust_result = await db.execute(
            select(Customer.name).where(Customer.id == t.customer_id)
        )
        name = cust_result.scalar() or "Unknown"

        items.append({
            "id": t.id,
            "customer_id": t.customer_id,
            "customer_name": name,
            "status": t.status,
            "suppress_promotions": t.suppress_promotions,
            "description": t.description,
            "created_at": str(t.created_at),
            "resolved_at": str(t.resolved_at) if t.resolved_at else None,
        })

    return {"total": len(items), "tickets": items}


@router.patch("/tickets/{ticket_id}")
async def update_ticket(
    ticket_id: int,
    request: TicketUpdateRequest,
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update a ticket status."""
    result = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id)
    )
    ticket = result.scalar_one_or_none()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    ticket.status = request.status
    if request.status == "resolved":
        ticket.resolved_at = datetime.utcnow()
        ticket.suppress_promotions = False

    await db.flush()

    return {
        "status": "success",
        "ticket_id": ticket_id,
        "new_status": request.status,
    }


@router.get("/engagement-events")
async def get_engagement_events(
    user: TokenPayload = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50),
    customer_id: int = Query(default=0),
):
    """Get agent-to-agent engagement events (audit trail)."""
    query = select(EngagementEvent).order_by(EngagementEvent.created_at.desc())
    if customer_id:
        query = query.where(EngagementEvent.customer_id == customer_id)
    query = query.limit(limit)

    result = await db.execute(query)
    events = result.scalars().all()

    return {
        "total": len(events),
        "events": [
            {
                "id": e.id,
                "customer_id": e.customer_id,
                "agent_source": e.agent_source,
                "event_type": e.event_type,
                "payload": e.payload_json,
                "created_at": str(e.created_at),
            }
            for e in events
        ],
    }
