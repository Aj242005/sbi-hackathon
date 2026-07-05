"""
Project SANJOG — Mocked Banking Tools
Simulates core banking operations against PostgreSQL for the demo.
All financial actions require explicit confirmation before execution.
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.models.customer import Customer
from app.models.transaction import Transaction

logger = logging.getLogger("sanjog.tools.banking")


@tool
async def get_balance(customer_id: int) -> dict:
    """
    Get the account balance for a customer.
    Returns account number, balance, and last login time.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        customer = result.scalar_one_or_none()

        if not customer:
            return {"error": f"Customer {customer_id} not found"}

        return {
            "customer_name": customer.name,
            "account_number": customer.account_number,
            "balance": customer.account_balance,
            "currency": "INR",
            "last_login": str(customer.last_login) if customer.last_login else None,
        }


@tool
async def get_recent_transactions(customer_id: int, limit: int = 10) -> dict:
    """
    Get recent transactions for a customer.
    Returns the most recent transactions ordered by date.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Transaction)
            .where(Transaction.customer_id == customer_id)
            .order_by(Transaction.txn_date.desc())
            .limit(limit)
        )
        txns = result.scalars().all()

        return {
            "customer_id": customer_id,
            "transaction_count": len(txns),
            "transactions": [
                {
                    "id": t.id,
                    "amount": t.amount,
                    "direction": t.direction,
                    "narration": t.raw_narration,
                    "category": t.recipient_category,
                    "date": str(t.txn_date),
                }
                for t in txns
            ],
        }


@tool
async def get_account_info(customer_id: int) -> dict:
    """
    Get full account information for a customer including profile details.
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        customer = result.scalar_one_or_none()

        if not customer:
            return {"error": f"Customer {customer_id} not found"}

        return {
            "customer_name": customer.name,
            "account_number": customer.account_number,
            "balance": customer.account_balance,
            "email": customer.email,
            "phone": customer.phone,
            "location": customer.location,
            "credit_score": customer.credit_score,
            "income_band": customer.income_band,
            "account_age_days": (datetime.now(timezone.utc) - customer.created_at.replace(tzinfo=timezone.utc)).days if customer.created_at else None,
        }


@tool
async def create_fd(
    customer_id: int,
    amount: float,
    tenure_months: int,
    interest_rate: float = 7.1,
) -> dict:
    """
    Create a Fixed Deposit (FD) for a customer.
    This is a MOCKED operation — simulates FD creation by deducting balance
    and recording a transaction.
    IMPORTANT: This tool should only be called AFTER the user confirms the action.
    """
    if amount < 1000:
        return {"error": "Minimum FD amount is ₹1,000"}
    if tenure_months < 7 or tenure_months > 120:
        return {"error": "FD tenure must be between 7 and 120 months"}

    async with async_session_factory() as session:
        result = await session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        customer = result.scalar_one_or_none()

        if not customer:
            return {"error": f"Customer {customer_id} not found"}

        if customer.account_balance < amount:
            return {
                "error": f"Insufficient balance. Available: ₹{customer.account_balance:,.2f}, Required: ₹{amount:,.2f}"
            }

        # Deduct balance
        new_balance = customer.account_balance - amount
        await session.execute(
            update(Customer)
            .where(Customer.id == customer_id)
            .values(account_balance=new_balance)
        )

        # Create transaction record
        fd_number = f"FD{uuid.uuid4().hex[:8].upper()}"
        maturity_amount = round(amount * (1 + interest_rate / 100) ** (tenure_months / 12), 2)

        txn = Transaction(
            customer_id=customer_id,
            amount=amount,
            direction="debit",
            raw_narration=f"FD Creation - {fd_number} - {tenure_months} months @ {interest_rate}%",
            recipient_category="investment",
            recipient_type="business",
            spend_theme="savings-oriented",
            txn_date=datetime.utcnow(),
        )
        session.add(txn)
        await session.commit()

        logger.info(f"FD created: {fd_number} for customer {customer_id}, amount ₹{amount}")

        return {
            "status": "success",
            "fd_number": fd_number,
            "amount": amount,
            "tenure_months": tenure_months,
            "interest_rate": interest_rate,
            "maturity_amount": maturity_amount,
            "new_balance": new_balance,
            "message": f"Fixed Deposit {fd_number} created successfully! Amount: ₹{amount:,.2f}, Tenure: {tenure_months} months, Expected maturity: ₹{maturity_amount:,.2f}",
        }


@tool
async def transfer_funds(
    from_customer_id: int,
    to_account_number: str,
    amount: float,
    narration: str = "Fund Transfer",
) -> dict:
    """
    Transfer funds from one account to another.
    This is a MOCKED operation — simulates fund transfer.
    IMPORTANT: This tool should only be called AFTER the user confirms the action.
    """
    if amount <= 0:
        return {"error": "Transfer amount must be positive"}
    if amount > 500000:
        return {"error": "Maximum single transfer limit is ₹5,00,000"}

    async with async_session_factory() as session:
        # Get sender
        result = await session.execute(
            select(Customer).where(Customer.id == from_customer_id)
        )
        sender = result.scalar_one_or_none()

        if not sender:
            return {"error": "Sender account not found"}

        if sender.account_balance < amount:
            return {
                "error": f"Insufficient balance. Available: ₹{sender.account_balance:,.2f}"
            }

        # Check if recipient exists (by account number)
        result = await session.execute(
            select(Customer).where(Customer.account_number == to_account_number)
        )
        recipient = result.scalar_one_or_none()

        # Deduct from sender
        sender_new_balance = sender.account_balance - amount
        await session.execute(
            update(Customer)
            .where(Customer.id == from_customer_id)
            .values(account_balance=sender_new_balance)
        )

        # Credit to recipient (if they exist in our system)
        recipient_name = "External Account"
        if recipient:
            await session.execute(
                update(Customer)
                .where(Customer.id == recipient.id)
                .values(account_balance=Customer.account_balance + amount)
            )
            recipient_name = recipient.name

        # Create debit transaction for sender
        ref_number = f"TXN{uuid.uuid4().hex[:10].upper()}"
        debit_txn = Transaction(
            customer_id=from_customer_id,
            amount=amount,
            direction="debit",
            raw_narration=f"NEFT to {recipient_name} - {narration} - Ref: {ref_number}",
            recipient_category="peer-to-peer",
            recipient_type="individual",
            spend_theme="essentials",
            txn_date=datetime.utcnow(),
        )
        session.add(debit_txn)

        # Create credit transaction for recipient (if internal)
        if recipient:
            credit_txn = Transaction(
                customer_id=recipient.id,
                amount=amount,
                direction="credit",
                raw_narration=f"NEFT from {sender.name} - {narration} - Ref: {ref_number}",
                txn_date=datetime.utcnow(),
            )
            session.add(credit_txn)

        await session.commit()

        logger.info(f"Transfer: ₹{amount} from customer {from_customer_id} to {to_account_number}")

        return {
            "status": "success",
            "reference_number": ref_number,
            "amount": amount,
            "to_account": to_account_number,
            "to_name": recipient_name,
            "new_balance": sender_new_balance,
            "message": f"₹{amount:,.2f} transferred successfully to {recipient_name} ({to_account_number}). Ref: {ref_number}",
        }


@tool
async def get_fd_details(customer_id: int) -> dict:
    """
    Get existing FD details for a customer (looks up FD transactions).
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Transaction)
            .where(
                Transaction.customer_id == customer_id,
                Transaction.raw_narration.like("FD Creation%"),
            )
            .order_by(Transaction.txn_date.desc())
        )
        fds = result.scalars().all()

        if not fds:
            return {
                "customer_id": customer_id,
                "fd_count": 0,
                "message": "No Fixed Deposits found for this customer.",
                "fds": [],
            }

        return {
            "customer_id": customer_id,
            "fd_count": len(fds),
            "fds": [
                {
                    "narration": fd.raw_narration,
                    "amount": fd.amount,
                    "created_date": str(fd.txn_date),
                }
                for fd in fds
            ],
        }


# Export all tools for the voice agent
BANKING_TOOLS = [
    get_balance,
    get_recent_transactions,
    get_account_info,
    create_fd,
    transfer_funds,
    get_fd_details,
]
