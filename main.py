"""
Webhook Receiver Service - FastAPI Application
"""
import hashlib
import hmac
import json
from typing import Dict, Any
from datetime import datetime

from fastapi import FastAPI, Request, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from config import get_settings
from database import init_db, get_db, WebhookEvent

# Initialize FastAPI app
app = FastAPI(
    title="Webhook Receiver Service",
    description="A secure webhook receiver with database storage and idempotency",
    version="1.0.0"
)

settings = get_settings()


def verify_signature(payload: bytes, signature: str) -> bool:
    """
    Verify the webhook signature using HMAC-SHA256.
    
    Args:
        payload: Raw request body as bytes
        signature: Signature from X-Signature header
        
    Returns:
        True if signature is valid, False otherwise
    """
    expected_signature = hmac.new(
        settings.webhook_secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(expected_signature, signature)


def generate_event_id(payload: Dict[str, Any]) -> str:
    """
    Generate a unique event ID from the payload.
    Uses SHA256 hash of the payload for idempotency.
    
    Args:
        payload: The webhook payload dictionary
        
    Returns:
        Hexadecimal hash string as event ID
    """
    payload_str = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(payload_str.encode()).hexdigest()


@app.on_event("startup")
async def startup_event():
    """Initialize database on application startup."""
    init_db()
    print("✅ Database initialized successfully")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "Webhook Receiver",
        "version": "1.0.0",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/webhook")
async def receive_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Receive and process webhook POST requests.
    
    - Validates X-Signature header
    - Stores payload in database
    - Implements idempotency (prevents duplicates)
    - Returns clean JSON response
    """
    # Get signature from header
    signature = request.headers.get("X-Signature")
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Signature header"
        )
    
    # Get raw body for signature verification
    body = await request.body()
    
    # Verify signature
    if not verify_signature(body, signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature"
        )
    
    # Parse JSON payload
    try:
        payload = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload"
        )
    
    # Generate event ID for idempotency
    event_id = generate_event_id(payload)
    
    # Get client IP
    client_ip = request.client.host if request.client else None
    
    # Try to store in database (idempotency check)
    try:
        webhook_event = WebhookEvent(
            event_id=event_id,
            payload=json.dumps(payload),
            source_ip=client_ip,
            received_at=datetime.utcnow()
        )
        db.add(webhook_event)
        db.commit()
        db.refresh(webhook_event)
        
        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={
                "status": "success",
                "message": "Webhook received and stored",
                "event_id": event_id,
                "received_at": webhook_event.received_at.isoformat()
            }
        )
        
    except IntegrityError:
        # Duplicate event - idempotency in action
        db.rollback()
        
        # Fetch existing event
        existing_event = db.query(WebhookEvent).filter(
            WebhookEvent.event_id == event_id
        ).first()
        
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "duplicate",
                "message": "Webhook already processed (idempotent)",
                "event_id": event_id,
                "original_received_at": existing_event.received_at.isoformat() if existing_event else None
            }
        )


@app.get("/events")
async def list_events(
    limit: int = 10,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    List stored webhook events.
    
    Query parameters:
    - limit: Maximum number of events to return (default: 10)
    - offset: Number of events to skip (default: 0)
    """
    events = db.query(WebhookEvent).order_by(
        WebhookEvent.received_at.desc()
    ).limit(limit).offset(offset).all()
    
    total_count = db.query(WebhookEvent).count()
    
    return {
        "total": total_count,
        "limit": limit,
        "offset": offset,
        "events": [
            {
                "id": event.id,
                "event_id": event.event_id,
                "payload": json.loads(event.payload),
                "received_at": event.received_at.isoformat(),
                "source_ip": event.source_ip
            }
            for event in events
        ]
    }


@app.get("/events/{event_id}")
async def get_event(event_id: str, db: Session = Depends(get_db)):
    """Get a specific event by its event_id."""
    event = db.query(WebhookEvent).filter(
        WebhookEvent.event_id == event_id
    ).first()
    
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found"
        )
    
    return {
        "id": event.id,
        "event_id": event.event_id,
        "payload": json.loads(event.payload),
        "received_at": event.received_at.isoformat(),
        "source_ip": event.source_ip
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )
