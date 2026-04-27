# StayEase AI Agent

> **Junior AI Engineer Take-Home Assessment**  
> An AI-powered booking assistant for StayEase — Bangladesh's short-term accommodation rental platform.

---

## 1.1 System Overview

StayEase AI Agent is a conversational booking assistant built with **LangGraph** and **FastAPI**. Guests interact with the agent through a REST API; the agent classifies each message into one of three intents — *search*, *details*, or *book* — and calls the appropriate tool to query or write to a **PostgreSQL** database. Natural language understanding and generation are handled by **Groq's** hosted Llama-3 70B model via the LangChain integration. If a guest asks anything outside the three supported intents the agent escalates to a human operator.

```mermaid
flowchart TD
    Guest["🧑 Guest\n(HTTP Client)"]
    API["⚡ FastAPI Backend\napp/main.py\nPOST /api/chat/{id}/message\nGET  /api/chat/{id}/history"]
    LG["🔀 LangGraph Agent\nrouter → agent → tools → responder"]
    LLM["🧠 Groq LLM\nLlama-3 70B\n(intent + NL generation)"]
    Tools["🔧 Tool Layer\nsearch_available_properties\nget_listing_details\ncreate_booking"]
    DB["🗄️ PostgreSQL\nlistings | bookings | conversations"]

    Guest -->|"POST message (JSON)"| API
    API -->|"invoke(state)"| LG
    LG -->|"prompt + tool_calls"| LLM
    LLM -->|"AIMessage (tool_calls)"| LG
    LG -->|"call tool"| Tools
    Tools -->|"SELECT / INSERT"| DB
    DB -->|"result rows"| Tools
    Tools -->|"ToolMessage (JSON)"| LG
    LG -->|"final AIMessage"| API
    API -->|"MessageResponse (JSON)"| Guest
```

---

## 1.2 Conversation Flow

**Scenario:** Guest says *"I need a room in Cox's Bazar for 2 nights for 2 guests"*

| Step | Actor | Action |
|------|-------|--------|
| 1 | **Guest** | Sends `POST /api/chat/conv-001/message` with `"message": "I need a room in Cox's Bazar for 2 nights for 2 guests"` |
| 2 | **FastAPI** | Validates the request body, wraps the text as a `HumanMessage`, builds initial `AgentState`, and calls `stayease_graph.ainvoke(state)` |
| 3 | **router_node** | Scans the message for keywords. Finds *"room"*, *"need a"* → sets `intent = "search"`, `escalate = False` |
| 4 | **agent_node** | Sends full conversation + system prompt to Groq LLM (tools bound). LLM parses *"Cox's Bazar"*, *"2 nights"*, *"2 guests"* and emits a `tool_call` for `search_available_properties` with `location="Cox's Bazar"`, `check_in="2025-06-01"`, `check_out="2025-06-03"`, `num_guests=2` |
| 5 | **tool_node** | Executes `search_available_properties`. Queries `listings` table filtered by location, capacity ≥ 2, and no conflicting bookings. Returns 2 matching properties. Sets `state["search_results"]` |
| 6 | **agent_node** (2nd pass) | Receives `ToolMessage` with JSON results. No more tool calls — routes to `responder_node` |
| 7 | **responder_node** | LLM formats the results into a friendly message listing property names, types, prices in BDT, and ratings |
| 8 | **FastAPI** | Extracts the final `AIMessage`, bundles `data.properties`, and returns `MessageResponse` |
| 9 | **Guest** | Receives: `"I found 2 properties in Cox's Bazar: Sea Pearl Beach Resort (৳4,500/night) and Inani Beach Villa (৳7,200/night)..."` |

---

## 1.3 LangGraph State Design

```python
class AgentState(TypedDict):
    conversation_id: str          # Links this turn to a DB conversation record
    messages: list[BaseMessage]   # Full chat history; required by LangChain LLMs
    intent: Optional[str]         # Routing signal produced by router_node
    location: Optional[str]       # Search parameter extracted from guest message
    check_in: Optional[str]       # ISO-8601 arrival date for search / booking
    check_out: Optional[str]      # ISO-8601 departure date for search / booking
    num_guests: Optional[int]     # Guest count to filter by property capacity
    selected_listing_id: Optional[str]   # Tracks which property the guest is focused on
    search_results: Optional[list[dict]] # Raw results from search tool for the responder
    listing_details: Optional[dict]      # Full listing data from details tool
    booking_confirmed: bool              # True once create_booking succeeds
    booking_id: Optional[str]           # UUID returned by create_booking for confirmation
    error_message: Optional[str]        # Surface non-fatal tool errors to the guest
    escalate: bool                      # True → skip agent, go straight to escalation_node
```

---

## 1.4 Node Design

### Node 1 — `router_node`
- **What it does:** Classifies the guest's latest message into one of four intents: `search`, `details`, `book`, or `escalate`.
- **Updates state:** `intent`, `escalate`
- **Next node:** `agent_node` (in-scope) OR `escalation_node` (out-of-scope)

---

### Node 2 — `agent_node`
- **What it does:** Sends the full message history to the Groq LLM (tools bound) and receives either a direct response or one-or-more tool calls.
- **Updates state:** `messages` ← appends `AIMessage` (possibly with `tool_calls`)
- **Next node:** `tool_node` (tool calls present) OR `responder_node` (plain reply)

---

### Node 3 — `tool_node`
- **What it does:** Executes every tool call attached to the latest `AIMessage` and wraps each result in a `ToolMessage`.
- **Updates state:** `messages`, `search_results`, `listing_details`, `booking_id`, `booking_confirmed`, `error_message`
- **Next node:** `agent_node` (loops back so LLM can summarise results)

---

### Node 4 — `responder_node`
- **What it does:** Invokes the LLM one final time (no tools) to turn raw tool results into a clean, guest-facing natural language reply.
- **Updates state:** `messages` ← appends final `AIMessage`
- **Next node:** `END`

---

### Node 5 — `escalation_node`
- **What it does:** Returns a fixed polite message telling the guest their request is outside scope and a human will follow up.
- **Updates state:** `messages`, `escalate = True`
- **Next node:** `END`

---

## 1.5 Tool Definitions

### `search_available_properties`

| | |
|--|--|
| **When used** | Guest asks to search / find / browse available rooms |
| **Input parameters** | `location: str`, `check_in: date`, `check_out: date`, `num_guests: int`, `max_price_per_night: float \| None` |
| **Output format** | `{ "status": "success", "count": int, "properties": [{ "listing_id", "name", "type", "location", "price_per_night_bdt", "total_bdt", "capacity", "rating", "thumbnail_url" }] }` |

---

### `get_listing_details`

| | |
|--|--|
| **When used** | Guest asks for more information about a specific property |
| **Input parameters** | `listing_id: str` (UUID from a previous search result) |
| **Output format** | `{ "status": "success" \| "not_found", "listing": { "listing_id", "name", "type", "description", "address", "price_per_night_bdt", "capacity", "bedrooms", "bathrooms", "amenities", "house_rules", "rating", "review_count", "host_name", "host_phone", "photos" } }` |

---

### `create_booking`

| | |
|--|--|
| **When used** | Guest explicitly confirms they want to book (e.g. "Yes, book it", "Confirm") |
| **Input parameters** | `listing_id: str`, `guest_name: str`, `guest_email: str`, `guest_phone: str`, `check_in: date`, `check_out: date`, `num_guests: int` |
| **Output format** | `{ "status": "success" \| "unavailable" \| "error", "booking": { "booking_id", "listing_name", "guest_name", "check_in", "check_out", "nights", "price_per_night_bdt", "total_price_bdt", "status": "confirmed", "created_at" } }` |

---

## 1.6 Database Schema

### `listings`

| Column | Type | Notes |
|--------|------|-------|
| `id` | `UUID` PRIMARY KEY | Auto-generated listing identifier |
| `name` | `VARCHAR(255)` NOT NULL | Property display name |
| `type` | `VARCHAR(50)` NOT NULL | `hotel_room` \| `apartment` \| `villa` \| `guesthouse` |
| `description` | `TEXT` | Long-form property description |
| `location` | `VARCHAR(100)` NOT NULL | City / area (e.g. "Cox's Bazar") |
| `address` | `TEXT` | Full street address |
| `price_per_night_bdt` | `NUMERIC(10,2)` NOT NULL | Nightly rate in Bangladeshi Taka |
| `capacity` | `SMALLINT` NOT NULL | Maximum number of guests |
| `bedrooms` | `SMALLINT` NOT NULL | Number of bedrooms |
| `bathrooms` | `SMALLINT` NOT NULL | Number of bathrooms |
| `amenities` | `TEXT[]` | Array of amenity strings |
| `house_rules` | `TEXT[]` | Array of house rule strings |
| `rating` | `NUMERIC(3,2)` | Average guest rating (0.00–5.00) |
| `review_count` | `INTEGER` DEFAULT 0 | Total number of guest reviews |
| `host_name` | `VARCHAR(255)` | Property host / owner name |
| `host_phone` | `VARCHAR(20)` | Host contact number |
| `photos` | `TEXT[]` | Array of photo URLs |
| `is_active` | `BOOLEAN` DEFAULT TRUE | Soft-delete / deactivation flag |
| `created_at` | `TIMESTAMPTZ` DEFAULT NOW() | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` DEFAULT NOW() | Last modification timestamp |

---

### `bookings`

| Column | Type | Notes |
|--------|------|-------|
| `id` | `UUID` PRIMARY KEY | Auto-generated booking identifier |
| `listing_id` | `UUID` REFERENCES `listings(id)` | Foreign key to the booked property |
| `conversation_id` | `UUID` | Links booking to the chat session |
| `guest_name` | `VARCHAR(255)` NOT NULL | Guest's full name |
| `guest_email` | `VARCHAR(255)` NOT NULL | Guest email for confirmation |
| `guest_phone` | `VARCHAR(20)` NOT NULL | Guest mobile (Bangladeshi format) |
| `check_in` | `DATE` NOT NULL | Arrival date |
| `check_out` | `DATE` NOT NULL | Departure date |
| `num_guests` | `SMALLINT` NOT NULL | Number of guests in this booking |
| `nights` | `SMALLINT` NOT NULL | Computed: `check_out - check_in` |
| `price_per_night_bdt` | `NUMERIC(10,2)` NOT NULL | Rate at time of booking (snapshot) |
| `total_price_bdt` | `NUMERIC(10,2)` NOT NULL | `price_per_night_bdt × nights` |
| `status` | `VARCHAR(20)` DEFAULT `'confirmed'` | `confirmed` \| `cancelled` \| `completed` |
| `created_at` | `TIMESTAMPTZ` DEFAULT NOW() | Booking creation timestamp |

---

### `conversations`

| Column | Type | Notes |
|--------|------|-------|
| `id` | `UUID` PRIMARY KEY | Matches the `conversation_id` used in the API |
| `guest_id` | `VARCHAR(255)` | Optional stable guest identifier |
| `messages` | `JSONB` NOT NULL | Full message array `[{role, content, timestamp}]` |
| `last_intent` | `VARCHAR(20)` | Most recent classified intent |
| `escalated` | `BOOLEAN` DEFAULT FALSE | True if session was escalated to human |
| `created_at` | `TIMESTAMPTZ` DEFAULT NOW() | Session start time |
| `updated_at` | `TIMESTAMPTZ` DEFAULT NOW() | Last message time |

---

## Project Structure

```
stayease-agent/
├── agent/
│   ├── __init__.py
│   ├── state.py        # AgentState TypedDict
│   ├── nodes.py        # Node functions + routing conditions
│   ├── tools.py        # @tool decorated tool definitions
│   └── graph.py        # StateGraph construction & compilation
├── app/
│   ├── __init__.py
│   └── main.py         # FastAPI application & endpoints
├── README.md           # This document
├── api.md              # API contract
├── requirements.txt
├── .env.example
└── .gitignore
```

## Getting Started

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/stayease-agent.git
cd stayease-agent

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env and add your GROQ_API_KEY and DATABASE_URL

# 5. Run the API server
uvicorn app.main:app --reload --port 8000

# 6. Open the interactive API docs
# http://localhost:8000/docs
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.11+ |
| Agent Framework | LangGraph 0.2 |
| LLM Integration | LangChain + Groq (Llama-3 70B) |
| API Framework | FastAPI + Uvicorn |
| Database | PostgreSQL 16 |
| ORM / Driver | SQLAlchemy 2 / asyncpg |
| Validation | Pydantic v2 |

## License

MIT — StayEase Engineering Team
