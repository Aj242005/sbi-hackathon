"""
Project SANJOG — Database Query Tools
Tools for agents to query customer data, transactions, offers, surveys, and tickets.
"""

import logging
from datetime import datetime, timezone, timedelta

from langchain_core.tools import tool
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.offer import Offer
from app.models.survey import Survey
from app.models.ticket import Ticket
from app.models.churn_score import ChurnScore
from app.models.engagement_event import EngagementEvent

logger = logging.getLogger("sanjog.tools.db")


@tool
async def get_customer_profile(customer_id: int) -> dict:
    """Get detailed customer profile including demographics and account info."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        c = result.scalar_one_or_none()
        if not c:
            return {"error": f"Customer {customer_id} not found"}

        now = datetime.now(timezone.utc)
        last_login_dt = c.last_login.replace(tzinfo=timezone.utc) if c.last_login else None
        days_since_login = (now - last_login_dt).days if last_login_dt else None

        return {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "dob": str(c.dob) if c.dob else None,
            "age": (now.date() - c.dob).days // 365 if c.dob else None,
            "location": c.location,
            "income_band": c.income_band,
            "credit_score": c.credit_score,
            "account_balance": c.account_balance,
            "days_since_login": days_since_login,
            "account_age_days": (now - c.created_at.replace(tzinfo=timezone.utc)).days if c.created_at else None,
        }


@tool
async def get_customer_transactions_summary(customer_id: int) -> dict:
    """
    Get a summary of a customer's transaction patterns.
    Returns spend breakdown by category, theme, and monthly trends.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Transaction).where(Transaction.customer_id == customer_id)
        )
        txns = result.scalars().all()

        if not txns:
            return {"customer_id": customer_id, "message": "No transactions found"}

        debits = [t for t in txns if t.direction == "debit"]
        credits = [t for t in txns if t.direction == "credit"]

        # Category breakdown
        category_spend = {}
        theme_spend = {}
        for t in debits:
            if t.recipient_category:
                category_spend[t.recipient_category] = category_spend.get(t.recipient_category, 0) + t.amount
            if t.spend_theme:
                theme_spend[t.spend_theme] = theme_spend.get(t.spend_theme, 0) + t.amount

        return {
            "customer_id": customer_id,
            "total_transactions": len(txns),
            "total_debits": round(sum(t.amount for t in debits), 2),
            "total_credits": round(sum(t.amount for t in credits), 2),
            "debit_count": len(debits),
            "credit_count": len(credits),
            "average_debit": round(sum(t.amount for t in debits) / len(debits), 2) if debits else 0,
            "category_breakdown": {k: round(v, 2) for k, v in sorted(category_spend.items(), key=lambda x: -x[1])},
            "theme_breakdown": {k: round(v, 2) for k, v in sorted(theme_spend.items(), key=lambda x: -x[1])},
            "unclassified_count": sum(1 for t in debits if not t.recipient_category),
        }


@tool
async def get_customer_offers(customer_id: int) -> dict:
    """Get all offers for a customer."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(Offer)
            .where(Offer.customer_id == customer_id)
            .order_by(Offer.created_at.desc())
        )
        offers = result.scalars().all()

        return {
            "customer_id": customer_id,
            "offer_count": len(offers),
            "offers": [
                {
                    "id": o.id,
                    "product": o.product_name,
                    "text": o.offer_text,
                    "probability": o.conversion_probability,
                    "status": o.status,
                    "source": o.source_agent,
                    "created_at": str(o.created_at),
                }
                for o in offers
            ],
        }


@tool
async def check_promotion_suppression(customer_id: int) -> dict:
    """
    Check if a customer has any open tickets with promotion suppression.
    Used by Acquisition Agent to skip unhappy customers.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Ticket).where(
                and_(
                    Ticket.customer_id == customer_id,
                    Ticket.suppress_promotions == True,
                    Ticket.status != "resolved",
                )
            )
        )
        suppressed_tickets = result.scalars().all()

        return {
            "customer_id": customer_id,
            "is_suppressed": len(suppressed_tickets) > 0,
            "active_suppression_tickets": len(suppressed_tickets),
            "ticket_ids": [t.id for t in suppressed_tickets],
        }


@tool
async def get_customers_for_scoring(
    min_credit_score: int = 0,
    income_band: str = "",
    location: str = "",
    max_results: int = 20,
) -> dict:
    """
    Get a list of customers matching criteria for lead scoring.
    Used by the Acquisition Agent to find potential leads.
    """
    async with async_session_factory() as session:
        query = select(Customer).where(Customer.role == "customer")

        if min_credit_score:
            query = query.where(Customer.credit_score >= min_credit_score)
        if income_band:
            query = query.where(Customer.income_band == income_band)
        if location:
            query = query.where(Customer.location == location)

        query = query.limit(max_results)
        result = await session.execute(query)
        customers = result.scalars().all()

        return {
            "count": len(customers),
            "customers": [
                {
                    "id": c.id,
                    "name": c.name,
                    "location": c.location,
                    "income_band": c.income_band,
                    "credit_score": c.credit_score,
                    "balance": c.account_balance,
                }
                for c in customers
            ],
        }


@tool
async def get_inactive_customers(days_threshold: int = 45) -> dict:
    """
    Get customers who haven't logged in for more than the threshold days.
    Used by the Retention Agent for churn detection.
    """
    now = datetime.utcnow()
    cutoff = now - timedelta(days=days_threshold)

    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(
                and_(
                    Customer.role == "customer",
                    Customer.last_login < cutoff,
                )
            )
        )
        customers = result.scalars().all()

        return {
            "threshold_days": days_threshold,
            "inactive_count": len(customers),
            "customers": [
                {
                    "id": c.id,
                    "name": c.name,
                    "email": c.email,
                    "days_since_login": (now - c.last_login).days if c.last_login else None,
                    "balance": c.account_balance,
                    "credit_score": c.credit_score,
                }
                for c in customers
            ],
        }


DB_TOOLS = [
    get_customer_profile,
    get_customer_transactions_summary,
    get_customer_offers,
    check_promotion_suppression,
    get_customers_for_scoring,
    get_inactive_customers,
]
