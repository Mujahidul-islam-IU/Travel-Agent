# StayEase AI Agent — API Contract

> **Base URL:** `http://localhost:8000`  
> **Content-Type:** `application/json`  
> **Auth:** None (add Bearer token in production)

---

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/chat/{conversation_id}/message` | Send a guest message and receive an agent reply |
| `GET` | `/api/chat/{conversation_id}/history` | Retrieve full conversation history |
| `GET` | `/health` | Service health check |

---

## POST `/api/chat/{conversation_id}/message`

Submit a guest message. The agent classifies the intent, calls the appropriate
tool, and returns a natural language reply plus optional structured data.

### Path Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `conversation_id` | `string` (UUID v4) | ✅ | Unique session identifier. Create a new UUID per conversation. |

### Request Body

```json
{
  "message": "I need a room in Cox's Bazar for 2 nights for 2 guests",
  "guest_id": "guest-bd-00123"
}
```

| Field | Type | Required | Constraints | Description |
|-------|------|----------|-------------|-------------|
| `message` | `string` | ✅ | 1–2000 chars | Guest's free-text message |
| `guest_id` | `string` | ❌ | — | Optional stable guest identifier for personalisation |

### Response `200 OK`

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "message_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "reply": "I found 2 properties in Cox's Bazar! Here are the options:\n\n1. **Sea Pearl Beach Resort** — Hotel Room · ৳4,500/night · ⭐ 4.7\n2. **Inani Beach Villa** — Villa · ৳7,200/night · ⭐ 4.9\n\nWould you like more details about either property?",
  "intent": "search",
  "escalated": false,
  "data": {
    "properties": [
      {
        "listing_id": "a1b2c3d4-0001-0000-0000-000000000001",
        "name": "Sea Pearl Beach Resort",
        "type": "hotel_room",
        "location": "Cox's Bazar",
        "price_per_night_bdt": 4500.0,
        "total_bdt": 9000.0,
        "capacity": 4,
        "rating": 4.7,
        "thumbnail_url": "https://cdn.stayease.com.bd/listings/sea-pearl.jpg"
      },
      {
        "listing_id": "a1b2c3d4-0002-0000-0000-000000000002",
        "name": "Inani Beach Villa",
        "type": "villa",
        "location": "Cox's Bazar",
        "price_per_night_bdt": 7200.0,
        "total_bdt": 14400.0,
        "capacity": 6,
        "rating": 4.9,
        "thumbnail_url": "https://cdn.stayease.com.bd/listings/inani-villa.jpg"
      }
    ]
  },
  "timestamp": "2025-06-01T10:00:00Z"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `conversation_id` | `string` | Echoes the path parameter |
| `message_id` | `string` (UUID) | Unique ID for this specific reply |
| `reply` | `string` | Agent's natural language response |
| `intent` | `string \| null` | Classified intent: `search` \| `details` \| `book` \| `escalate` |
| `escalated` | `boolean` | `true` if routed to a human agent |
| `data` | `object \| null` | Structured payload — see variants below |
| `timestamp` | `string` (ISO-8601) | Server timestamp of the reply |

#### `data` payload variants

**Search result** (`intent = "search"`):
```json
{
  "properties": [ { "listing_id", "name", "type", "location",
                    "price_per_night_bdt", "total_bdt", "capacity",
                    "rating", "thumbnail_url" } ]
}
```

**Listing details** (`intent = "details"`):
```json
{
  "listing": {
    "listing_id": "...",
    "name": "Sea Pearl Beach Resort",
    "type": "hotel_room",
    "description": "Stunning sea-view room…",
    "location": "Cox's Bazar",
    "address": "Marine Drive Road, Cox's Bazar Sadar",
    "price_per_night_bdt": 4500.0,
    "capacity": 4,
    "bedrooms": 2,
    "bathrooms": 2,
    "amenities": ["AC", "WiFi", "Sea View", "Balcony", "Hot Water"],
    "house_rules": ["No smoking inside", "Check-in: 2:00 PM"],
    "rating": 4.7,
    "review_count": 312,
    "host_name": "StayEase Hospitality Ltd.",
    "host_phone": "+8801711000001",
    "photos": ["https://cdn.stayease.com.bd/listings/sea-pearl-1.jpg"]
  }
}
```

**Booking confirmation** (`intent = "book"`):
```json
{
  "booking": {
    "booking_id": "e4eaaaf2-d142-11e1-b3e4-080027620cdd",
    "listing_name": "Sea Pearl Beach Resort",
    "guest_name": "Rahim Uddin",
    "guest_email": "rahim@example.com",
    "check_in": "2025-06-01",
    "check_out": "2025-06-03",
    "num_guests": 2,
    "nights": 2,
    "price_per_night_bdt": 4500.0,
    "total_price_bdt": 9000.0,
    "status": "confirmed",
    "created_at": "2025-05-20T10:00:00Z"
  }
}
```

**Escalation** (`intent = "escalate"`):
```json
null
```

### Error Responses

| HTTP Status | When | Body |
|-------------|------|------|
| `422 Unprocessable Entity` | Invalid request body (e.g. empty message) | `{ "detail": [...] }` |
| `500 Internal Server Error` | Agent / LLM failure | `{ "detail": "Agent error: <message>" }` |

---

## GET `/api/chat/{conversation_id}/history`

Retrieve the full ordered message history for a conversation.

### Path Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `conversation_id` | `string` | ✅ | The conversation session ID |

### Response `200 OK`

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "messages": [
    {
      "role": "user",
      "content": "I need a room in Cox's Bazar for 2 nights for 2 guests",
      "timestamp": "2025-06-01T10:00:00Z"
    },
    {
      "role": "assistant",
      "content": "I found 2 properties in Cox's Bazar! ...",
      "timestamp": "2025-06-01T10:00:01Z"
    }
  ],
  "total_messages": 2
}
```

| Field | Type | Description |
|-------|------|-------------|
| `conversation_id` | `string` | Echoes the path parameter |
| `messages` | `array` | Chronological list of all turns |
| `messages[].role` | `string` | `"user"` or `"assistant"` |
| `messages[].content` | `string` | Raw message text |
| `messages[].timestamp` | `string` (ISO-8601) | When the message was recorded |
| `total_messages` | `integer` | Total number of messages in this session |

### Error Responses

| HTTP Status | When | Body |
|-------------|------|------|
| `404 Not Found` | `conversation_id` has never been used | `{ "detail": "Conversation '...' not found." }` |

---

## GET `/health`

Lightweight liveness probe for load balancers and monitoring.

### Response `200 OK`

```json
{
  "status": "ok",
  "service": "StayEase AI Agent",
  "version": "1.0.0"
}
```

---

## Example Conversation Flow

```bash
# 1. Search for a property
curl -X POST http://localhost:8000/api/chat/conv-001/message \
  -H "Content-Type: application/json" \
  -d '{"message": "I need a room in Cox'\''s Bazar for 2 nights for 2 guests"}'

# 2. Ask for details on the first result
curl -X POST http://localhost:8000/api/chat/conv-001/message \
  -H "Content-Type: application/json" \
  -d '{"message": "Tell me more about Sea Pearl Beach Resort"}'

# 3. Book it
curl -X POST http://localhost:8000/api/chat/conv-001/message \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Yes, book it. My name is Rahim Uddin, email rahim@example.com, phone +8801712345678, check-in 2025-06-01, 2 guests"
  }'

# 4. Retrieve history
curl http://localhost:8000/api/chat/conv-001/history
```

---

## Interactive Docs

Once the server is running, the full Swagger UI and ReDoc are available at:

- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **OpenAPI JSON:** [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)
