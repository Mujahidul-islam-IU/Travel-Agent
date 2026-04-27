"""
main.py — FastAPI Application for StayEase AI Agent

Provides two REST endpoints:
  POST /api/chat/{conversation_id}/message   — Send a guest message
  GET  /api/chat/{conversation_id}/history  — Retrieve conversation history

The agent graph is invoked per message; LangGraph's MemorySaver checkpointer
retains state across turns within the same conversation_id thread.
"""

from __future__ import annotations

# ── Load .env FIRST — must happen before any LangChain/Groq imports ───────────
from dotenv import load_dotenv
load_dotenv()

import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Path
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from agent.graph import stayease_graph
from agent.state import AgentState

# ── App Setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="StayEase AI Agent API",
    description=(
        "Conversational AI agent for StayEase — Bangladesh's short-term "
        "accommodation rental platform. Supports property search, listing "
        "details, and booking creation."
    ),
    version="1.0.0",
    contact={"name": "StayEase Engineering", "email": "engineering@stayease.com.bd"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response Schemas ────────────────────────────────────────────────

class MessageRequest(BaseModel):
    """Body sent by the client when submitting a guest message."""

    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Guest's message text.",
        examples=["I need a room in Cox's Bazar for 2 nights for 2 guests"],
    )
    guest_id: Optional[str] = Field(
        default=None,
        description="Optional stable guest identifier for personalisation.",
        examples=["guest-bd-00123"],
    )


class MessageResponse(BaseModel):
    """Response returned after the agent processes one guest message."""

    conversation_id: str
    message_id: str
    reply: str = Field(description="Agent's natural language response.")
    intent: Optional[str] = Field(
        default=None,
        description="Classified intent: search | details | book | escalate.",
    )
    escalated: bool = Field(
        default=False,
        description="True if the request was routed to a human agent.",
    )
    data: Optional[dict[str, Any]] = Field(
        default=None,
        description="Structured payload (search results, booking confirmation, etc.).",
    )
    timestamp: str


class ConversationMessage(BaseModel):
    """Single message entry in the conversation history."""

    role: str = Field(description="'user' or 'assistant'.")
    content: str
    timestamp: str


class HistoryResponse(BaseModel):
    """Full conversation history for a given conversation_id."""

    conversation_id: str
    messages: list[ConversationMessage]
    total_messages: int


# ── In-memory conversation store (replace with PostgreSQL in production) ───────
# Maps conversation_id → list of raw message dicts for history retrieval.
_conversation_store: dict[str, list[dict[str, Any]]] = {}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.post(
    "/api/chat/{conversation_id}/message",
    response_model=MessageResponse,
    status_code=200,
    summary="Send a guest message",
    tags=["Chat"],
)
async def send_message(
    conversation_id: str = Path(
        ...,
        description="Unique conversation session ID (UUID v4 recommended).",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    ),
    body: MessageRequest = ...,
) -> MessageResponse:
    """
    Submit a guest message to the StayEase AI agent and receive a reply.

    The agent classifies the intent, calls the appropriate tool (search,
    details, or book), and returns a natural language response together
    with any structured data (property list, booking confirmation, etc.).
    """
    if not conversation_id:
        raise HTTPException(status_code=422, detail="conversation_id must not be empty.")

    # ── Build initial state for this turn ─────────────────────────────────────
    human_msg = HumanMessage(content=body.message)

    state: AgentState = {
        "conversation_id": conversation_id,
        "messages": [human_msg],
        "intent": None,
        "location": None,
        "check_in": None,
        "check_out": None,
        "num_guests": None,
        "selected_listing_id": None,
        "search_results": None,
        "listing_details": None,
        "booking_confirmed": False,
        "booking_id": None,
        "error_message": None,
        "escalate": False,
    }

    config = {"configurable": {"thread_id": conversation_id}}

    # ── Invoke the LangGraph agent ────────────────────────────────────────────
    try:
        result: AgentState = await stayease_graph.ainvoke(state, config=config)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent error: {exc}") from exc

    # ── Extract the final assistant reply ─────────────────────────────────────
    ai_messages = [m for m in result["messages"] if isinstance(m, AIMessage)]
    reply_text = ai_messages[-1].content if ai_messages else "I'm sorry, something went wrong."

    # ── Build structured data payload ─────────────────────────────────────────
    data: Optional[dict[str, Any]] = None
    if result.get("search_results"):
        data = {"properties": result["search_results"]}
    elif result.get("listing_details"):
        data = {"listing": result["listing_details"]}
    elif result.get("booking_confirmed"):
        data = {
            "booking": {
                "booking_id": result.get("booking_id"),
                "status": "confirmed",
            }
        }

    # ── Persist to in-memory store ────────────────────────────────────────────
    ts = datetime.utcnow().isoformat() + "Z"
    _conversation_store.setdefault(conversation_id, [])
    _conversation_store[conversation_id].append({"role": "user", "content": body.message, "timestamp": ts})
    _conversation_store[conversation_id].append({"role": "assistant", "content": reply_text, "timestamp": ts})

    return MessageResponse(
        conversation_id=conversation_id,
        message_id=str(uuid.uuid4()),
        reply=reply_text,
        intent=result.get("intent"),
        escalated=result.get("escalate", False),
        data=data,
        timestamp=ts,
    )


@app.get(
    "/api/chat/{conversation_id}/history",
    response_model=HistoryResponse,
    status_code=200,
    summary="Get conversation history",
    tags=["Chat"],
)
async def get_history(
    conversation_id: str = Path(
        ...,
        description="Conversation session ID.",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    ),
) -> HistoryResponse:
    """
    Return the full message history for an existing conversation.

    Messages are ordered chronologically (oldest first).
    Returns HTTP 404 if the conversation_id has never been used.
    """
    raw = _conversation_store.get(conversation_id)
    if raw is None:
        raise HTTPException(
            status_code=404,
            detail=f"Conversation '{conversation_id}' not found.",
        )

    messages = [ConversationMessage(**m) for m in raw]

    return HistoryResponse(
        conversation_id=conversation_id,
        messages=messages,
        total_messages=len(messages),
    )


# ── Health Check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """Returns 200 OK when the service is running."""
    return {"status": "ok", "service": "StayEase AI Agent", "version": "1.0.0"}
