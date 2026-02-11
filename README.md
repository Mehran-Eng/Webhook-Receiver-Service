# Webhook Receiver Service

A secure, production-ready webhook receiver service built with FastAPI that validates incoming webhooks, stores them in a database, and implements idempotency to prevent duplicate processing.

## Features

✅ **Secure Validation**: HMAC-SHA256 signature verification using shared secret  
✅ **Database Storage**: Persistent storage using SQLite (easily switchable to PostgreSQL)  
✅ **Idempotency**: Automatic duplicate detection and prevention  
✅ **Clean API**: RESTful endpoints with proper status codes and JSON responses  
✅ **Event Retrieval**: Query stored webhook events  
✅ **Production Ready**: Proper error handling, logging, and configuration management

## Project Structure

```
webhook-receiver/
├── main.py              # FastAPI application and webhook endpoint
├── database.py          # SQLAlchemy models and database utilities
├── config.py            # Configuration management
├── requirements.txt     # Python dependencies
├── .env.example         # Environment variables template
├── .gitignore          # Git ignore rules
└── README.md           # This file
```

## Prerequisites

- Python 3.8 or higher
- pip (Python package manager)

## Installation & Setup

### 1. Clone or Download the Project

```bash
cd task\ a
```

### 2. Create Virtual Environment (Recommended)

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
# source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file from the example:

```bash
copy .env.example .env
```

Edit `.env` and set your webhook secret:

```env
WEBHOOK_SECRET=your-super-secret-key-here
DATABASE_URL=sqlite:///./webhooks.db
HOST=0.0.0.0
PORT=8000
```

> **Important**: Use a strong, random secret for `WEBHOOK_SECRET` in production!

## Running Locally

### Start the Server

```bash
python main.py
```

Or using uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The service will be available at: `http://localhost:8000`

### API Documentation

FastAPI automatically generates interactive API documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## API Endpoints

### 1. Health Check

```http
GET /
```

**Response:**
```json
{
  "status": "healthy",
  "service": "Webhook Receiver",
  "version": "1.0.0",
  "timestamp": "2026-02-11T13:37:14.123456"
}
```

### 2. Receive Webhook

```http
POST /webhook
Headers:
  X-Signature: <hmac-sha256-signature>
  Content-Type: application/json

Body:
{
  "event": "user.created",
  "data": {
    "user_id": 123,
    "email": "user@example.com"
  }
}
```

**Success Response (201 Created):**
```json
{
  "status": "success",
  "message": "Webhook received and stored",
  "event_id": "a1b2c3d4e5f6...",
  "received_at": "2026-02-11T13:37:14.123456"
}
```

**Duplicate Response (200 OK):**
```json
{
  "status": "duplicate",
  "message": "Webhook already processed (idempotent)",
  "event_id": "a1b2c3d4e5f6...",
  "original_received_at": "2026-02-11T13:30:00.000000"
}
```

**Error Responses:**
- `401 Unauthorized`: Missing or invalid signature
- `400 Bad Request`: Invalid JSON payload

### 3. List Events

```http
GET /events?limit=10&offset=0
```

**Response:**
```json
{
  "total": 42,
  "limit": 10,
  "offset": 0,
  "events": [
    {
      "id": 1,
      "event_id": "a1b2c3d4e5f6...",
      "payload": { "event": "user.created", "data": {...} },
      "received_at": "2026-02-11T13:37:14.123456",
      "source_ip": "192.168.1.100"
    }
  ]
}
```

### 4. Get Specific Event

```http
GET /events/{event_id}
```

**Response:**
```json
{
  "id": 1,
  "event_id": "a1b2c3d4e5f6...",
  "payload": { "event": "user.created", "data": {...} },
  "received_at": "2026-02-11T13:37:14.123456",
  "source_ip": "192.168.1.100"
}
```

## Testing the Webhook

### Generate Signature

Use this Python script to generate a valid signature:

```python
import hmac
import hashlib
import json

secret = "your-super-secret-key-here"
payload = {"event": "test", "data": {"message": "Hello"}}
payload_bytes = json.dumps(payload).encode()

signature = hmac.new(
    secret.encode(),
    payload_bytes,
    hashlib.sha256
).hexdigest()

print(f"Signature: {signature}")
```

### Send Test Webhook (using curl)

```bash
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Signature: <generated-signature>" \
  -d '{"event":"test","data":{"message":"Hello"}}'
```

### Send Test Webhook (using Python)

```python
import requests
import hmac
import hashlib
import json

url = "http://localhost:8000/webhook"
secret = "your-super-secret-key-here"
payload = {"event": "test", "data": {"message": "Hello"}}

# Generate signature
payload_bytes = json.dumps(payload).encode()
signature = hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()

# Send request
response = requests.post(
    url,
    json=payload,
    headers={"X-Signature": signature}
)

print(response.status_code)
print(response.json())
```

## How It Works

### 1. Signature Validation

The service validates incoming webhooks using HMAC-SHA256:

1. Client creates signature: `HMAC-SHA256(secret, payload)`
2. Client sends webhook with `X-Signature` header
3. Server computes expected signature using the same method
4. Server compares signatures using constant-time comparison
5. Request is rejected if signatures don't match

### 2. Idempotency

The service prevents duplicate processing:

1. Generate event ID from payload hash: `SHA256(payload)`
2. Try to insert event with unique event_id
3. If event_id already exists, return 200 with "duplicate" status
4. If new event, store and return 201 with "success" status

This ensures the same webhook payload is only processed once, even if sent multiple times.

## Database

### SQLite (Default)

The service uses SQLite by default for simplicity. The database file `webhooks.db` is created automatically.

### PostgreSQL (Production)

For production, use PostgreSQL:

1. Install PostgreSQL driver:
```bash
pip install psycopg2-binary
```

2. Update `.env`:
```env
DATABASE_URL=postgresql://username:password@localhost/webhook_db
```

### Database Schema

```sql
CREATE TABLE webhook_events (
    id INTEGER PRIMARY KEY,
    event_id VARCHAR(255) UNIQUE NOT NULL,
    payload TEXT NOT NULL,
    received_at DATETIME NOT NULL,
    source_ip VARCHAR(45)
);

CREATE INDEX idx_event_id ON webhook_events(event_id);
CREATE INDEX idx_received_at ON webhook_events(received_at);
```

## Security Best Practices

1. **Strong Secret**: Use a cryptographically random secret (32+ characters)
2. **HTTPS**: Always use HTTPS in production
3. **Rate Limiting**: Consider adding rate limiting for production
4. **Input Validation**: Validate payload structure based on your requirements
5. **Environment Variables**: Never commit `.env` file to version control

## Deployment

### Using Docker (Optional)

Create `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Build and run:

```bash
docker build -t webhook-receiver .
docker run -p 8000:8000 --env-file .env webhook-receiver
```

## Troubleshooting

### Database Locked Error (SQLite)

If you get "database is locked" errors, ensure only one instance is running or switch to PostgreSQL.

### Signature Validation Fails

- Ensure the secret matches on both client and server
- Verify payload is sent as-is (no modifications)
- Check that signature is computed from raw bytes, not string

## License

MIT License - feel free to use for your client projects!

## Support

For issues or questions, please check the API documentation at `/docs` or review the code comments.
