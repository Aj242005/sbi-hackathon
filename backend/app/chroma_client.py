"""
Project SANJOG — ChromaDB Client
Vector database for RAG memory: product catalog, transaction narrations, FAQ/policy docs.
"""

from __future__ import annotations
from typing import Optional, Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from app.config import get_settings

settings = get_settings()

# Global client reference
_chroma_client: Any = None

# Collection names
PRODUCT_CATALOG_COLLECTION = "product_catalog"
TXN_NARRATIONS_COLLECTION = "txn_narrations"
FAQ_POLICY_COLLECTION = "faq_policy"


def init_chroma() -> Any:
    """Initialize ChromaDB HTTP client connection. Called on app startup."""
    global _chroma_client

    _chroma_client = chromadb.HttpClient(
        host=settings.chroma_host,
        port=settings.chroma_port,
        settings=ChromaSettings(
            anonymized_telemetry=False,
        ),
    )

    # Ensure collections exist (get_or_create is idempotent)
    _chroma_client.get_or_create_collection(
        name=PRODUCT_CATALOG_COLLECTION,
        metadata={"description": "Bank product descriptions for RAG in Acquisition & Voice agents"},
    )
    _chroma_client.get_or_create_collection(
        name=TXN_NARRATIONS_COLLECTION,
        metadata={"description": "Cached classified transaction narrations for similarity lookup"},
    )
    _chroma_client.get_or_create_collection(
        name=FAQ_POLICY_COLLECTION,
        metadata={"description": "Banking FAQ and policy documents for Voice Agent grounding"},
    )

    return _chroma_client


def get_chroma() -> Any:
    """Get the ChromaDB client."""
    if _chroma_client is None:
        raise RuntimeError("ChromaDB not initialized. Call init_chroma() first.")
    return _chroma_client


def get_collection(name: str) -> Any:
    """Get a specific ChromaDB collection by name."""
    client = get_chroma()
    return client.get_collection(name)


def get_product_catalog() -> Any:
    """Get the product catalog collection."""
    return get_collection(PRODUCT_CATALOG_COLLECTION)


def get_txn_narrations() -> Any:
    """Get the transaction narrations collection."""
    return get_collection(TXN_NARRATIONS_COLLECTION)


def get_faq_policy() -> Any:
    """Get the FAQ/policy documents collection."""
    return get_collection(FAQ_POLICY_COLLECTION)
