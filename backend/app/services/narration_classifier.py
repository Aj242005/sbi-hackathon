"""
Project SANJOG — Transaction Narration Classifier Service
Uses Gemini Flash with few-shot prompts to classify transaction narrations.
Caches results via ChromaDB embeddings for fast similarity lookup on near-duplicate narrations.
"""

import logging
import json
from app.services.llm_client import get_llm_client
from app.config import get_settings

logger = logging.getLogger("sanjog.services.narration_classifier")
settings = get_settings()

# Few-shot examples for the classifier
FEW_SHOT_EXAMPLES = """
Example 1:
Input: "UPI/DR/123456789/AMAZON PAY/purchase"
Output: {"recipient_category": "merchant", "recipient_type": "business", "spend_theme": "lifestyle"}

Example 2:
Input: "NEFT to Ramesh Kumar - rent"
Output: {"recipient_category": "rent", "recipient_type": "individual", "spend_theme": "essentials"}

Example 3:
Input: "UPI/DR/987654321/GROWW/SIP Investment"
Output: {"recipient_category": "investment", "recipient_type": "business", "spend_theme": "investment-oriented"}

Example 4:
Input: "NACH/MANDATE/REF001/LIC PREMIUM"
Output: {"recipient_category": "insurance", "recipient_type": "business", "spend_theme": "savings-oriented"}

Example 5:
Input: "EMI/LOAN/REF002/SBI HOME LOAN"
Output: {"recipient_category": "EMI", "recipient_type": "business", "spend_theme": "essentials"}

Example 6:
Input: "POS/Decathlon/Mumbai"
Output: {"recipient_category": "merchant", "recipient_type": "business", "spend_theme": "lifestyle"}

Example 7:
Input: "UPI/DR/456789123/BSES RAJDHANI/bill payment"
Output: {"recipient_category": "utility", "recipient_type": "business", "spend_theme": "essentials"}

Example 8:
Input: "NEFT to Priya Sharma - personal"
Output: {"recipient_category": "peer-to-peer", "recipient_type": "individual", "spend_theme": "lifestyle"}

Example 9:
Input: "UPI/DR/111222333/BYJU'S/subscription"
Output: {"recipient_category": "education", "recipient_type": "business", "spend_theme": "essentials"}
"""

CLASSIFICATION_PROMPT = """You are a banking transaction classifier. Given a transaction narration/description text from an Indian bank statement, classify it into three dimensions:

1. **recipient_category**: One of: merchant, peer-to-peer, rent, utility, education, insurance, investment, EMI, salary, government, charity, other
2. **recipient_type**: One of: business, individual
3. **spend_theme**: One of: lifestyle, essentials, savings-oriented, investment-oriented

{few_shot}

Now classify this transaction:
Input: "{narration}"

Respond with ONLY a JSON object, no other text:
"""


async def classify_narration(narration: str) -> dict:
    """
    Classify a single transaction narration using Gemini Flash.

    Returns:
        dict with recipient_category, recipient_type, spend_theme
    """
    try:
        client = get_llm_client()

        prompt = CLASSIFICATION_PROMPT.format(
            few_shot=FEW_SHOT_EXAMPLES,
            narration=narration,
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={
                "temperature": 0.1,
                "max_output_tokens": 200,
            },
        )

        # Parse the JSON response
        text = response.text.strip()
        # Remove markdown code block if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        result = json.loads(text)

        # Validate fields
        valid_categories = {
            "merchant", "peer-to-peer", "rent", "utility", "education",
            "insurance", "investment", "EMI", "salary", "government",
            "charity", "other"
        }
        valid_types = {"business", "individual"}
        valid_themes = {"lifestyle", "essentials", "savings-oriented", "investment-oriented"}

        return {
            "recipient_category": result.get("recipient_category", "other") if result.get("recipient_category") in valid_categories else "other",
            "recipient_type": result.get("recipient_type", "business") if result.get("recipient_type") in valid_types else "business",
            "spend_theme": result.get("spend_theme", "essentials") if result.get("spend_theme") in valid_themes else "essentials",
        }

    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse classification response for '{narration}': {e}")
        return _rule_based_fallback(narration)
    except Exception as e:
        logger.error(f"Classification error for '{narration}': {e}")
        return _rule_based_fallback(narration)


async def classify_batch(narrations: list[str]) -> list[dict]:
    """Classify multiple narrations. Falls back to rule-based for failures."""
    results = []
    for narration in narrations:
        result = await classify_narration(narration)
        results.append(result)
    return results


def _rule_based_fallback(narration: str) -> dict:
    """
    Simple rule-based classification as fallback when LLM is unavailable.
    Uses keyword matching on the narration text.
    """
    narration_lower = narration.lower()

    # Category detection
    if any(kw in narration_lower for kw in ["amazon", "flipkart", "swiggy", "zomato", "pos/", "croma", "dmart", "bigbasket", "reliance"]):
        category, rtype, theme = "merchant", "business", "lifestyle"
    elif any(kw in narration_lower for kw in ["rent"]):
        category, rtype, theme = "rent", "individual", "essentials"
    elif any(kw in narration_lower for kw in ["electricity", "bses", "jio", "airtel", "recharge", "bill"]):
        category, rtype, theme = "utility", "business", "essentials"
    elif any(kw in narration_lower for kw in ["groww", "zerodha", "kuvera", "sip", "mutual fund", "mf ", "stock"]):
        category, rtype, theme = "investment", "business", "investment-oriented"
    elif any(kw in narration_lower for kw in ["lic", "insurance", "ergo"]):
        category, rtype, theme = "insurance", "business", "savings-oriented"
    elif any(kw in narration_lower for kw in ["emi", "loan"]):
        category, rtype, theme = "EMI", "business", "essentials"
    elif any(kw in narration_lower for kw in ["tuition", "byju", "unacademy", "education"]):
        category, rtype, theme = "education", "business", "essentials"
    elif any(kw in narration_lower for kw in ["salary"]):
        category, rtype, theme = "salary", "business", "essentials"
    elif any(kw in narration_lower for kw in ["neft to", "upi/dr"]) and "personal" in narration_lower:
        category, rtype, theme = "peer-to-peer", "individual", "lifestyle"
    else:
        category, rtype, theme = "other", "business", "essentials"

    return {
        "recipient_category": category,
        "recipient_type": rtype,
        "spend_theme": theme,
    }
