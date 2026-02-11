# Webhook Receiver Service - Architecture Documentation

## 📋 Overview

This is a production-ready webhook receiver service built with FastAPI that provides secure webhook ingestion, validation, storage, and idempotency guarantees.

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     External Webhook Sender                  │
│                  (Client's webhook source)                   │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            │ HTTPS POST /webhook
                            │ Headers: X-Signature
                            │ Body: JSON payload
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Application                     │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  1. Signature Validation (HMAC-SHA256)                 │ │
│  │     ├─ Extract X-Signature header                      │ │
│  │     ├─ Compute expected signature                      │ │
│  │     └─ Constant-time comparison                        │ │
│  └────────────────────────────────────────────────────────┘ │
│                            │                                 │
│                            ▼                                 │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  2. Payload Processing                                 │ │
│  │     ├─ Parse JSON payload                              │ │
│  │     ├─ Generate event_id (SHA256 hash)                 │ │
│  │     └─ Extract client IP                               │ │
│  └────────────────────────────────────────────────────────┘ │
│                            │                                 │
│                            ▼                                 │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  3. Idempotency Check & Storage                        │ │
│  │     ├─ Attempt database insert                         │ │
│  │     ├─ Unique constraint on event_id                   │ │
│  │     └─ Return 201 (new) or 200 (duplicate)             │ │
│  └────────────────────────────────────────────────────────┘ │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    Database Layer (SQLAlchemy)               │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  webhook_events Table                                  │ │
│  │  ├─ id (Primary Key)                                   │ │
│  │  ├─ event_id (Unique, Indexed) ← Idempotency key       │ │
│  │  ├─ payload (JSON text)                                │ │
│  │  ├─ received_at (Timestamp)                            │ │
│  │  └─ source_ip (Client IP)                              │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  Storage: SQLite (dev) / PostgreSQL (production)            │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔧 Component Architecture

### 1. **Application Layer** (`main.py`)

**Responsibilities:**
- HTTP request handling
- Signature validation
- Business logic orchestration
- Response formatting

**Key Components:**

#### Signature Validation
```python
def verify_signature(payload: bytes, signature: str) -> bool
```
- Uses HMAC-SHA256 for cryptographic validation
- Constant-time comparison prevents timing attacks
- Validates against shared secret from environment

#### Event ID Generation
```python
def generate_event_id(payload: Dict[str, Any]) -> str
```
- Creates deterministic hash from payload
- Same payload = same event_id (idempotency key)
- Uses SHA256 for collision resistance

#### Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Health check |
| `/webhook` | POST | Receive webhooks |
| `/events` | GET | List stored events |
| `/events/{event_id}` | GET | Get specific event |

---

### 2. **Database Layer** (`database.py`)

**Responsibilities:**
- ORM model definitions
- Database connection management
- Session lifecycle handling

**Schema Design:**

```sql
CREATE TABLE webhook_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id VARCHAR(255) UNIQUE NOT NULL,  -- Idempotency key
    payload TEXT NOT NULL,                   -- JSON webhook data
    received_at DATETIME NOT NULL,           -- Timestamp
    source_ip VARCHAR(45)                    -- Client IP (IPv4/IPv6)
);

CREATE INDEX idx_event_id ON webhook_events(event_id);
CREATE INDEX idx_received_at ON webhook_events(received_at);
```

**Design Decisions:**
- `event_id` has UNIQUE constraint for idempotency
- Indexed for fast duplicate lookups
- `payload` stored as TEXT (JSON serialized)
- Timestamps for audit trail

---

### 3. **Configuration Layer** (`config.py`)

**Responsibilities:**
- Environment variable management
- Settings validation
- Configuration caching

**Environment Variables:**

| Variable | Purpose | Default |
|----------|---------|---------|
| `WEBHOOK_SECRET` | HMAC signing key | **Required** |
| `DATABASE_URL` | Database connection | `sqlite:///./webhooks.db` |
| `HOST` | Server bind address | `0.0.0.0` |
| `PORT` | Server port | `8000` |

**Features:**
- Pydantic-based validation
- Type safety
- Cached settings (singleton pattern)

---

## 🔐 Security Architecture

### 1. **Signature Validation Flow**

```
Client Side:
1. Create payload: {"event": "user.created", "data": {...}}
2. Serialize to JSON (canonical form)
3. signature = HMAC-SHA256(secret, payload_bytes)
4. Send POST with X-Signature header

Server Side:
1. Receive raw request body
2. Extract X-Signature header
3. Compute expected_signature = HMAC-SHA256(secret, body_bytes)
4. Compare using hmac.compare_digest() [constant-time]
5. Accept if match, reject (401) if mismatch
```

### 2. **Security Features**

✅ **HMAC-SHA256**: Industry-standard message authentication  
✅ **Constant-time comparison**: Prevents timing attacks  
✅ **Raw body validation**: Prevents payload tampering  
✅ **Environment-based secrets**: No hardcoded credentials  
✅ **Input validation**: JSON parsing with error handling  

---

## 🔄 Idempotency Architecture

### How It Works

```
Request 1:
Payload: {"event": "order.created", "order_id": 123}
         ↓
event_id = SHA256(payload) = "abc123..."
         ↓
Database INSERT → Success (201 Created)

Request 2 (duplicate):
Payload: {"event": "order.created", "order_id": 123}  [same]
         ↓
event_id = SHA256(payload) = "abc123..."  [same hash]
         ↓
Database INSERT → IntegrityError (unique constraint)
         ↓
Return 200 OK with "duplicate" status
```

### Benefits

- **Prevents duplicate processing**: Same webhook sent twice = stored once
- **Network resilience**: Safe to retry failed requests
- **Deterministic**: Same input always produces same event_id
- **Database-enforced**: UNIQUE constraint guarantees atomicity

---

## 📊 Data Flow Diagram

```
┌──────────┐
│  Client  │
└────┬─────┘
     │ 1. POST /webhook
     │    X-Signature: abc123...
     │    Body: {"event": "test"}
     ▼
┌─────────────────┐
│  FastAPI App    │
│  ┌───────────┐  │
│  │ Validate  │  │ 2. Check signature
│  │ Signature │  │    ✓ Valid
│  └─────┬─────┘  │
│        │        │
│  ┌─────▼─────┐  │
│  │  Generate │  │ 3. event_id = hash(payload)
│  │ Event ID  │  │    = "def456..."
│  └─────┬─────┘  │
│        │        │
│  ┌─────▼─────┐  │
│  │   Store   │  │ 4. INSERT INTO webhook_events
│  │ in DB     │  │    (event_id, payload, ...)
│  └─────┬─────┘  │
└────────┼────────┘
         │
    ┌────▼────┐
    │Database │ 5. Check UNIQUE constraint
    │         │    ├─ New: Store & return 201
    │         │    └─ Duplicate: return 200
    └─────────┘
```

---

## 🚀 Deployment Architecture

### Development (Current Setup)

```
┌─────────────────────────┐
│   Local Machine         │
│  ┌──────────────────┐   │
│  │  FastAPI Server  │   │
│  │  Port: 8000      │   │
│  └────────┬─────────┘   │
│           │             │
│  ┌────────▼─────────┐   │
│  │  SQLite DB       │   │
│  │  webhooks.db     │   │
│  └──────────────────┘   │
└─────────────────────────┘
```

### Production (Recommended)

```
┌──────────────────────────────────────────┐
│          Load Balancer / CDN             │
│              (HTTPS)                     │
└────────────────┬─────────────────────────┘
                 │
        ┌────────┴────────┐
        │                 │
┌───────▼──────┐  ┌───────▼──────┐
│  App Server  │  │  App Server  │  (Multiple instances)
│  (Gunicorn)  │  │  (Gunicorn)  │
└───────┬──────┘  └───────┬──────┘
        │                 │
        └────────┬────────┘
                 │
        ┌────────▼────────┐
        │   PostgreSQL    │  (Managed database)
        │   (RDS/Cloud)   │
        └─────────────────┘
```

---

## 📈 Scalability Considerations

### Current Capacity
- **SQLite**: Good for 100-1000 requests/day
- **Single instance**: Handles ~1000 concurrent connections

### Scaling Options

1. **Database Migration**
   - Switch to PostgreSQL for production
   - Supports concurrent writes
   - Better performance at scale

2. **Horizontal Scaling**
   - Deploy multiple app instances
   - Use load balancer
   - Shared PostgreSQL database

3. **Caching Layer**
   - Add Redis for duplicate detection
   - Faster idempotency checks
   - Session management

4. **Message Queue**
   - Add RabbitMQ/Kafka for async processing
   - Decouple ingestion from processing
   - Better fault tolerance

---

## 🔍 Monitoring & Observability

### Recommended Metrics

1. **Request Metrics**
   - Total requests/second
   - Success rate (201 vs 401)
   - Duplicate rate (200 responses)

2. **Performance Metrics**
   - Response time (p50, p95, p99)
   - Database query time
   - Signature validation time

3. **Error Metrics**
   - 401 Unauthorized rate
   - 400 Bad Request rate
   - 500 Internal errors

### Logging Points

- Signature validation failures (security audit)
- Duplicate webhook attempts
- Database errors
- Unusual payload sizes

---

## 🧪 Testing Strategy

### Unit Tests (Recommended)
- Signature generation/validation
- Event ID generation
- Idempotency logic

### Integration Tests (Included)
- End-to-end webhook flow
- Database operations
- API endpoints

### Load Tests (Future)
- Concurrent webhook submissions
- Database performance under load
- Memory usage patterns

---

## 🔄 Future Enhancements

### Potential Features

1. **Webhook Replay**
   - Endpoint to replay stored webhooks
   - Useful for debugging/recovery

2. **Filtering & Search**
   - Query by date range
   - Filter by event type
   - Full-text search on payload

3. **Rate Limiting**
   - Prevent abuse
   - Per-IP or per-client limits

4. **Webhook Forwarding**
   - Forward to downstream services
   - Retry logic for failures

5. **Admin Dashboard**
   - Web UI for viewing events
   - Statistics and analytics
   - Manual event management

---

## 📚 Technology Stack

| Component | Technology | Version | Purpose |
|-----------|-----------|---------|---------|
| **Framework** | FastAPI | 0.109.0 | Web framework |
| **Server** | Uvicorn | 0.27.0 | ASGI server |
| **ORM** | SQLAlchemy | 2.0.25 | Database abstraction |
| **Validation** | Pydantic | 2.5.3 | Data validation |
| **Database** | SQLite/PostgreSQL | - | Data storage |
| **Security** | HMAC-SHA256 | stdlib | Signature validation |

---

## 🎯 Design Principles

1. **Security First**: All webhooks validated before processing
2. **Idempotency**: Safe to retry, no duplicate processing
3. **Simplicity**: Minimal dependencies, easy to understand
4. **Scalability**: Easy migration path to production scale
5. **Observability**: Clear logging and error messages
6. **Standards**: RESTful API, standard HTTP status codes

---

## 📖 API Reference

### POST /webhook

**Request:**
```http
POST /webhook HTTP/1.1
Content-Type: application/json
X-Signature: <hmac-sha256-hex>

{
  "event": "user.created",
  "data": { ... }
}
```

**Response (Success):**
```json
{
  "status": "success",
  "message": "Webhook received and stored",
  "event_id": "abc123...",
  "received_at": "2026-02-11T13:00:00.000000"
}
```

**Response (Duplicate):**
```json
{
  "status": "duplicate",
  "message": "Webhook already processed (idempotent)",
  "event_id": "abc123...",
  "original_received_at": "2026-02-11T12:00:00.000000"
}
```

---

## 🛠️ Development Setup

See [README.md](README.md) for detailed setup instructions.

**Quick Start:**
```bash
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

---

## 📞 Support & Maintenance

### Common Issues

1. **Signature validation fails**
   - Verify secret matches on both sides
   - Check payload is sent as-is (no modifications)

2. **Database locked (SQLite)**
   - Only one writer at a time
   - Consider PostgreSQL for production

3. **Port already in use**
   - Change PORT in .env file
   - Kill existing process on port 8000

---

## 📄 License

This project is ready for client deployment and customization.

---

**Architecture Version:** 1.0.0  
**Last Updated:** 2026-02-11  
**Author:** Webhook Receiver Service Team
