"""
nodes.py — LangGraph Node Functions for StayEase Agent

Each function maps to one node in the graph.  Nodes receive the full
AgentState, perform one focused task, and return a partial state dict
that LangGraph merges into the shared state automatically.

Node execution order (happy-path for search):
    router_node → agent_node → tool_node → responder_node
    (escalation path: router_node → escalation_node)
"""

from __future__ import annotations

import json
from typing import Any

from dotenv import load_dotenv
load_dotenv()  # ensure GROQ_API_KEY is in env before ChatGroq initialises

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq

from agent.state import AgentState
from agent.tools import STAYEASE_TOOLS

# ── LLM Initialisation ────────────────────────────────────────────────────────
# Groq is used for ultra-low latency inference (Llama-3 70B).
# API key is read from the GROQ_API_KEY environment variable.
_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.1,   # near-deterministic for booking tasks
    max_tokens=1024,
)

# Bind the three StayEase tools so the LLM can call them via function-calling.
_llm_with_tools = _llm.bind_tools(STAYEASE_TOOLS)

from datetime import date

# ── System Prompt ─────────────────────────────────────────────────────────────
def get_system_prompt() -> str:
    return f"""You are the StayEase booking assistant — a helpful AI for a
short-term accommodation rental platform in Bangladesh.

Today's date is {date.today().isoformat()}. Whenever a guest asks for dates relative to today (like "tomorrow" or "next week" or "2 nights"), you must calculate the exact dates and use the YYYY-MM-DD format in your tool calls.

You can ONLY help guests with these three actions:
1. SEARCH   — Find available properties given location, dates, and guest count.
2. DETAILS  — Retrieve full information about a specific property.
3. BOOK     — Create a confirmed booking once the guest agrees to proceed.

If a guest asks about anything outside these three actions, politely explain
that you cannot help with that and offer to connect them with a human agent.

Always respond in clear, friendly English.
Prices are always in Bangladeshi Taka (BDT / ৳).
Never invent property data — only use what the tools return.
"""


# ── Node 1: Router ─────────────────────────────────────────────────────────────

def router_node(state: AgentState) -> dict[str, Any]:
    """
    Classify the guest's latest message into one of four intents:
    'search', 'details', 'book', or 'escalate'.

    Updates:  intent, escalate
    Next:     agent_node  (if intent in search/details/book)
              escalation_node  (if intent == 'escalate')
    """
    last_message: HumanMessage = state["messages"][-1]
    text = last_message.content.lower()

    # ── Rule-based intent classification (replace with LLM classifier if needed)
    if any(kw in text for kw in ["search", "find", "available", "room", "looking for",
                                   "need a", "i want", "show me", "নিতে চাই"]):
        intent = "search"
    elif any(kw in text for kw in ["details", "tell me more", "about this", "describe",
                                     "what is", "photos", "amenities", "rules"]):
        intent = "details"
    elif any(kw in text for kw in ["book", "confirm", "reserve", "yes", "proceed",
                                     "go ahead", "i'll take", "বুক"]):
        intent = "book"
    else:
        intent = "escalate"

    return {
        "intent": intent,
        "escalate": intent == "escalate",
    }


# ── Node 2: Agent (LLM + Tool-Calling) ────────────────────────────────────────

def agent_node(state: AgentState) -> dict[str, Any]:
    """
    Send the full conversation history to the LLM (with tools bound).
    The model either responds directly OR emits one or more tool_calls.

    Updates:  messages  (appends the AIMessage with optional tool_calls)
    Next:     tool_node  (if tool_calls present)
              responder_node  (if plain text response)
    """
    conversation = [SystemMessage(content=get_system_prompt())] + state["messages"]
    response: AIMessage = _llm_with_tools.invoke(conversation)

    return {"messages": [response]}


# ── Node 3: Tool Executor ──────────────────────────────────────────────────────

def tool_node(state: AgentState) -> dict[str, Any]:
    """
    Execute every tool_call attached to the latest AIMessage and append a
    ToolMessage for each result back into the message history.

    Updates:  messages, search_results, listing_details, booking_id,
              booking_confirmed, selected_listing_id, error_message
    Next:     agent_node  (so the LLM can summarise the tool results)
    """
    last_ai_message: AIMessage = state["messages"][-1]
    tool_calls = last_ai_message.tool_calls  # list[ToolCall]

    # Build a lookup map for fast dispatch
    tool_map = {t.name: t for t in STAYEASE_TOOLS}

    new_messages: list[ToolMessage] = []
    state_updates: dict[str, Any] = {}

    for call in tool_calls:
        tool_fn = tool_map.get(call["name"])

        if tool_fn is None:
            result = {"status": "error", "message": f"Unknown tool: {call['name']}"}
        else:
            try:
                result = tool_fn.invoke(call["args"])
            except Exception as exc:
                result = {"status": "error", "message": str(exc)}

        # ── Merge tool results into state for downstream nodes ───────────────
        if call["name"] == "search_available_properties" and result.get("status") == "success":
            state_updates["search_results"] = result.get("properties", [])

        elif call["name"] == "get_listing_details" and result.get("status") == "success":
            state_updates["listing_details"] = result.get("listing")
            state_updates["selected_listing_id"] = result["listing"]["listing_id"]

        elif call["name"] == "create_booking" and result.get("status") == "success":
            booking = result.get("booking", {})
            state_updates["booking_id"] = booking.get("booking_id")
            state_updates["booking_confirmed"] = True

        if result.get("status") == "error":
            state_updates["error_message"] = result.get("message", "Unknown error")

        new_messages.append(
            ToolMessage(
                content=json.dumps(result),
                tool_call_id=call["id"],
            )
        )

    return {"messages": new_messages, **state_updates}


# ── Node 4: Responder ──────────────────────────────────────────────────────────

def responder_node(state: AgentState) -> dict[str, Any]:
    """
    Run the LLM one final time (no tools bound) to compose a clean,
    guest-facing natural language response from the tool results in state.

    Updates:  messages  (appends the final AIMessage to be returned to the guest)
    Next:     END
    """
    conversation = [SystemMessage(content=get_system_prompt())] + state["messages"]
    final_response: AIMessage = _llm.invoke(conversation)

    return {"messages": [final_response]}


# ── Node 5: Escalation ─────────────────────────────────────────────────────────

def escalation_node(state: AgentState) -> dict[str, Any]:
    """
    Inform the guest that their request is out of scope and that a human
    agent will follow up.  No LLM call needed — uses a fixed polite response.

    Updates:  messages, escalate
    Next:     END
    """
    escalation_message = AIMessage(
        content=(
            "I'm sorry, I can only help with searching for properties, "
            "viewing listing details, and making bookings on StayEase. "
            "For anything else, I'll connect you with one of our human agents "
            "who will reach out shortly. 🙏"
        )
    )
    return {
        "messages": [escalation_message],
        "escalate": True,
    }


# ── Routing Condition ──────────────────────────────────────────────────────────

def route_after_router(state: AgentState) -> str:
    """
    Conditional edge evaluated after router_node.
    Returns the name of the next node to visit.
    """
    if state.get("escalate"):
        return "escalation_node"
    return "agent_node"


def route_after_agent(state: AgentState) -> str:
    """
    Conditional edge evaluated after agent_node.
    If the LLM emitted tool_calls, go to tool_node; otherwise respond directly.
    """
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tool_node"
    return "responder_node"
