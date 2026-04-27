"""
graph.py — LangGraph Graph Construction for StayEase Agent

Assembles all nodes and edges into a compiled StateGraph that can be
invoked like a callable: graph.invoke({"messages": [...], ...})

Graph topology
──────────────
                    ┌─────────────────┐
         START ──▶  │   router_node   │
                    └────────┬────────┘
                             │
               ┌─────────────┴─────────────┐
           escalate?                   in-scope?
               │                           │
               ▼                           ▼
      ┌─────────────────┐       ┌─────────────────┐
      │ escalation_node │       │   agent_node    │
      └────────┬────────┘       └────────┬────────┘
               │                         │
              END           ┌────────────┴────────────┐
                        tool_calls?              plain response?
                            │                        │
                            ▼                        ▼
                   ┌─────────────────┐    ┌──────────────────┐
                   │   tool_node     │    │  responder_node  │
                   └────────┬────────┘    └────────┬─────────┘
                            │                      │
                            ▼                     END
                   ┌─────────────────┐
                   │  agent_node     │  ◀── re-enter to summarise tool results
                   └─────────────────┘
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from agent.state import AgentState
from agent.nodes import (
    agent_node,
    escalation_node,
    responder_node,
    route_after_agent,
    route_after_router,
    router_node,
    tool_node,
)


def build_graph() -> StateGraph:
    """
    Construct and compile the StayEase LangGraph StateGraph.

    Returns a compiled graph that accepts AgentState and can be invoked
    either directly (graph.invoke) or streamed (graph.stream).

    Checkpointing uses MemorySaver (in-memory) so conversation state is
    preserved across turns within the same process.  For production, swap
    MemorySaver for AsyncPostgresSaver to persist across restarts.
    """

    # ── 1. Initialise the graph with our state schema ─────────────────────────
    builder = StateGraph(AgentState)

    # ── 2. Register nodes ─────────────────────────────────────────────────────
    builder.add_node("router_node", router_node)
    builder.add_node("agent_node", agent_node)
    builder.add_node("tool_node", tool_node)
    builder.add_node("responder_node", responder_node)
    builder.add_node("escalation_node", escalation_node)

    # ── 3. Entry edge ─────────────────────────────────────────────────────────
    builder.add_edge(START, "router_node")

    # ── 4. Conditional edge: after router, choose agent or escalation ─────────
    builder.add_conditional_edges(
        "router_node",
        route_after_router,
        {
            "agent_node": "agent_node",
            "escalation_node": "escalation_node",
        },
    )

    # ── 5. Conditional edge: after agent, choose tool_node or responder ───────
    builder.add_conditional_edges(
        "agent_node",
        route_after_agent,
        {
            "tool_node": "tool_node",
            "responder_node": "responder_node",
        },
    )

    # ── 6. After tool execution, always return to agent to form a response ────
    builder.add_edge("tool_node", "agent_node")

    # ── 7. Terminal edges ─────────────────────────────────────────────────────
    builder.add_edge("responder_node", END)
    builder.add_edge("escalation_node", END)

    # ── 8. Compile with in-memory checkpointing ───────────────────────────────
    memory = MemorySaver()
    graph = builder.compile(checkpointer=memory)

    return graph


# ── Singleton graph instance (imported by FastAPI app) ────────────────────────
stayease_graph = build_graph()


# ── Quick smoke-test (run: python -m agent.graph) ────────────────────────────
if __name__ == "__main__":
    from langchain_core.messages import HumanMessage

    initial_state: AgentState = {
        "conversation_id": "test-001",
        "messages": [HumanMessage(content="I need a room in Cox's Bazar for 2 nights for 2 guests")],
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

    config = {"configurable": {"thread_id": "test-001"}}

    for event in stayease_graph.stream(initial_state, config=config):
        for node_name, node_output in event.items():
            print(f"\n── {node_name} ──")
            msgs = node_output.get("messages", [])
            for m in msgs:
                print(f"  [{type(m).__name__}] {getattr(m, 'content', '')[:200]}")
