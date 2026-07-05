"""
Project SANJOG — Agent 1: Customer Acquisition Agent
Mines transaction metadata to score leads and auto-generate targeted product offers.
Differentiator: NLP transaction-narration classification.
"""

import json
import logging

from app.services.llm_client import get_llm_client
from app.config import get_settings
from app.agents.state import AgentState
from app.agents.tools.db_tools import (
    get_customer_profile,
    get_customer_transactions_summary,
    get_customer_offers,
    check_promotion_suppression,
    get_customers_for_scoring,
)
from app.agents.tools.offer_tools import store_offer
from app.agents.tools.churn_tools import log_engagement_event
from app.services.narration_classifier import classify_narration
from app.services.context_store import publish_agent_event

logger = logging.getLogger("sanjog.agents.acquisition")
settings = get_settings()

ACQUISITION_SYSTEM_PROMPT = """You are the Customer Acquisition Agent for an Indian bank (SBI). Your role is to analyze customer transaction patterns and generate personalized product recommendations.

You have access to the following tools:
1. get_customer_profile — Get customer demographics and account info
2. get_customer_transactions_summary — Get spend patterns broken down by category and theme
3. get_customer_offers — Check existing offers for a customer
4. check_promotion_suppression — Check if customer has suppressed promotions (do NOT offer to suppressed customers)
5. get_customers_for_scoring — Find customers matching segment criteria
6. store_offer — Save a generated offer to the database
7. log_engagement_event — Log your actions for the agent audit trail

Your workflow for scoring a single customer:
1. Check promotion suppression first — if suppressed, skip this customer entirely
2. Get customer profile and transaction summary
3. Analyze spend patterns to identify the best product match
4. Score the lead (conversion probability 0.0 - 1.0) based on:
   - Income band & credit score alignment with the product
   - Transaction patterns showing need/interest
   - Absence of similar existing offers
5. Generate a personalized offer text (2-3 sentences, specific to their patterns)
6. Store the offer
7. Log an engagement event

Product catalog to recommend from:
- SBI SimplySAVE Credit Card — for lifestyle/merchant heavy spenders
- SBI Personal Loan — for customers with high essential spending or EMI patterns
- SBI Fixed Deposit — for savings-oriented customers or high balances
- SBI Mutual Fund SIP — for investment-oriented customers
- SBI Home Loan — for high-income customers paying rent
- SBI Health Insurance — for customers without insurance transactions
- SBI Term Insurance — for customers with dependents (families)
- SBI Gold Loan — for customers needing quick liquidity
- SBI Car Loan — for high-income lifestyle spenders
- SBI Recurring Deposit — for consistent savers

IMPORTANT: Always be specific in your offer text. Reference actual spend patterns you observed. Never be generic.
You MUST invoke the tools via the tool calling mechanism to fetch data, log events, and store offers. Do NOT write mock code blocks or describe the calls textually. Call the tool directly when you need its information or action.
"""


async def run_acquisition_agent(state: AgentState) -> AgentState:
    """
    Acquisition Agent — analyzes customer data and generates targeted offers.
    Can operate on a single customer or a segment.
    """
    messages = state.get("messages", [])
    customer_id = state.get("customer_id")
    events_emitted = state.get("events_emitted", [])

    try:
        client = get_llm_client()

        # Build context from tools
        tools_list = [
            get_customer_profile,
            get_customer_transactions_summary,
            get_customer_offers,
            check_promotion_suppression,
            get_customers_for_scoring,
            store_offer,
            log_engagement_event,
        ]

        tool_map = {
            "get_customer_profile": get_customer_profile,
            "get_customer_transactions_summary": get_customer_transactions_summary,
            "get_customer_offers": get_customer_offers,
            "check_promotion_suppression": check_promotion_suppression,
            "get_customers_for_scoring": get_customers_for_scoring,
            "store_offer": store_offer,
            "log_engagement_event": log_engagement_event,
        }

        # Convert messages to Gemini format
        gemini_messages = []

        for msg in messages:
            content = msg.content if hasattr(msg, "content") else msg.get("content", "")
            role = "user"
            if hasattr(msg, "type"):
                role = "model" if msg.type == "ai" else "user"
            elif isinstance(msg, dict):
                role = "model" if msg.get("role") == "assistant" else "user"
            gemini_messages.append({"role": role, "parts": [{"text": content}]})

        # Prepend system prompt and mock model acknowledgment
        gemini_messages.insert(0, {"role": "user", "parts": [{"text": ACQUISITION_SYSTEM_PROMPT}]})
        gemini_messages.insert(1, {"role": "model", "parts": [{"text": "I understand. I am the Customer Acquisition Agent for SBI. I will use the tool-calling mechanism to fetch customer profiles, score leads, and generate personalized product offers."}]})

        agent_response = ""
        while True:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=gemini_messages,
                config={
                    "temperature": 0.3,
                    "max_output_tokens": 2000,
                    "tools": tools_list,
                },
            )

            # Check for function calls
            if response.function_calls:
                # Append model's turn to conversation history
                gemini_messages.append(response.candidates[0].content)

                # Process all function calls
                tool_parts = []
                for function_call in response.function_calls:
                    name = function_call.name
                    args = function_call.args
                    
                    logger.info(f"Acquisition Agent calling tool: {name} with args {args}")
                    
                    # Execute actual async tool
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
                gemini_messages.append({
                    "role": "user",
                    "parts": tool_parts
                })

                # Continue loop to generate final response based on tool results
                continue
            else:
                agent_response = response.text
                break

        # Publish event for downstream agents
        await publish_agent_event(
            customer_id=customer_id,
            source_agent="acquisition_agent",
            event_type="customer_preferences",
            payload={
                "analysis_complete": True,
                "response_summary": agent_response[:200],
            },
        )

        events_emitted.append({
            "source": "acquisition_agent",
            "type": "customer_preferences",
            "customer_id": customer_id,
        })

        return {
            **state,
            "current_agent": "acquisition_agent",
            "final_response": agent_response,
            "events_emitted": events_emitted,
        }

    except Exception as e:
        logger.error(f"Acquisition agent error: {e}")
        return {
            **state,
            "current_agent": "acquisition_agent",
            "final_response": f"I encountered an error while analyzing the customer data: {str(e)}",
            "events_emitted": events_emitted,
        }
