"""
state.py — LangGraph State Definition for StayEase Agent

Defines the shared state object that flows through every node in the graph.
All fields are immutable between nodes; nodes return updated copies.
"""

from __future__ import annotations

from typing import Annotated, Any, Optional
from typing_extensions import TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """
    Central state object shared across all LangGraph nodes.

    Each field is updated by one or more nodes as the conversation progresses.
    Using TypedDict keeps the schema explicit and makes type-checking possible.
    """

    # ── Conversation ──────────────────────────────────────────────────────────
    conversation_id: str
    """Unique ID for this conversation session; used to persist history in DB."""

    messages: Annotated[list[BaseMessage], add_messages]
    """Full message history (user + assistant turns) — required by LangChain chat models."""

    # ── Intent ────────────────────────────────────────────────────────────────
    intent: Optional[str]
    """
    Classified intent of the latest user message.
    One of: 'search' | 'details' | 'book' | 'escalate'.
    Drives the conditional routing edge after the router node.
    """

    # ── Search Parameters ─────────────────────────────────────────────────────
    location: Optional[str]
    """Destination location provided by the guest (e.g. 'Cox's Bazar')."""

    check_in: Optional[str]
    """Check-in date in ISO-8601 format (YYYY-MM-DD)."""

    check_out: Optional[str]
    """Check-out date in ISO-8601 format (YYYY-MM-DD)."""

    num_guests: Optional[int]
    """Number of guests; used to filter properties by capacity."""

    # ── Property Context ──────────────────────────────────────────────────────
    selected_listing_id: Optional[str]
    """UUID of the listing the guest is currently asking about or booking."""

    search_results: Optional[list[dict[str, Any]]]
    """Raw list of property dicts returned by search_available_properties tool."""

    listing_details: Optional[dict[str, Any]]
    """Full listing detail dict returned by get_listing_details tool."""

    # ── Booking ───────────────────────────────────────────────────────────────
    booking_confirmed: bool
    """True once create_booking has succeeded and a booking record exists."""

    booking_id: Optional[str]
    """UUID of the created booking returned by create_booking tool."""

    # ── Control Flow ──────────────────────────────────────────────────────────
    error_message: Optional[str]
    """Non-fatal error description surfaced to the guest when a tool call fails."""

    escalate: bool
    """
    When True the graph routes to the escalation node instead of trying to
    handle the request — triggered for out-of-scope messages.
    """
