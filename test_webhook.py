"""
Test script for the webhook receiver service.
Run this after starting the server to test the webhook endpoint.
"""
import requests
import hmac
import hashlib
import json
from datetime import datetime


def generate_signature(secret: str, payload: dict) -> str:
    """Generate HMAC-SHA256 signature for the payload."""
    payload_bytes = json.dumps(payload).encode()
    return hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()


def test_webhook():
    """Test the webhook endpoint with various scenarios."""
    
    base_url = "http://localhost:8000"
    secret = "your-super-secret-key-here"  # Match your .env file
    
    print("🧪 Testing Webhook Receiver Service\n")
    
    # Test 1: Health check
    print("1️⃣ Testing health check endpoint...")
    response = requests.get(f"{base_url}/")
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 2: Valid webhook
    print("2️⃣ Testing valid webhook...")
    payload = {
        "event": "user.created",
        "data": {
            "user_id": 12345,
            "email": "test@example.com",
            "timestamp": datetime.utcnow().isoformat()
        }
    }
    signature = generate_signature(secret, payload)
    
    response = requests.post(
        f"{base_url}/webhook",
        json=payload,
        headers={"X-Signature": signature}
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 3: Duplicate webhook (idempotency)
    print("3️⃣ Testing idempotency (sending same webhook again)...")
    response = requests.post(
        f"{base_url}/webhook",
        json=payload,
        headers={"X-Signature": signature}
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 4: Invalid signature
    print("4️⃣ Testing invalid signature...")
    response = requests.post(
        f"{base_url}/webhook",
        json=payload,
        headers={"X-Signature": "invalid-signature"}
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 5: Missing signature
    print("5️⃣ Testing missing signature...")
    response = requests.post(
        f"{base_url}/webhook",
        json=payload
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 6: Different webhook (should be stored)
    print("6️⃣ Testing different webhook...")
    payload2 = {
        "event": "order.completed",
        "data": {
            "order_id": 67890,
            "total": 99.99
        }
    }
    signature2 = generate_signature(secret, payload2)
    
    response = requests.post(
        f"{base_url}/webhook",
        json=payload2,
        headers={"X-Signature": signature2}
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}\n")
    
    # Test 7: List events
    print("7️⃣ Testing list events endpoint...")
    response = requests.get(f"{base_url}/events?limit=5")
    print(f"   Status: {response.status_code}")
    data = response.json()
    print(f"   Total events: {data['total']}")
    print(f"   Events returned: {len(data['events'])}\n")
    
    print("✅ All tests completed!")


if __name__ == "__main__":
    try:
        test_webhook()
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to the server.")
        print("   Make sure the server is running on http://localhost:8000")
    except Exception as e:
        print(f"❌ Error: {e}")
