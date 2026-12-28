#!/usr/bin/env python3
"""
Test script for sending webhook requests to the Gitea-Apprise relay.
"""

import json
import hmac
import hashlib
import requests
import sys

# Configuration
RELAY_URL = "http://localhost:5000/webhook"
WEBHOOK_SECRET = "your-secret-here"  # Must match docker-compose.yaml
AUTHORIZATION_HEADER = "Bearer your-token-here"  # Must match docker-compose.yaml

# Sample push event payload
SAMPLE_PUSH_EVENT = {
    "repository": {
        "full_name": "test/repo",
        "name": "repo",
        "owner": {"username": "test"}
    },
    "sender": {
        "username": "testuser",
        "email": "test@example.com"
    },
    "ref": "refs/heads/main",
    "commits": [
        {
            "id": "abc123",
            "message": "Test commit message\n\nThis is a test",
            "url": "https://git.example.com/test/repo/commit/abc123",
            "author": {
                "name": "Test User",
                "email": "test@example.com"
            }
        }
    ]
}

# Sample issue event payload
SAMPLE_ISSUE_EVENT = {
    "repository": {
        "full_name": "test/repo"
    },
    "sender": {
        "username": "testuser"
    },
    "action": "opened",
    "issue": {
        "number": 42,
        "title": "Test issue",
        "body": "This is a test issue"
    }
}

# Sample PR event payload
SAMPLE_PR_EVENT = {
    "repository": {
        "full_name": "test/repo"
    },
    "sender": {
        "username": "testuser"
    },
    "action": "opened",
    "pull_request": {
        "number": 10,
        "title": "Test PR",
        "body": "This is a test pull request"
    }
}

def generate_signature(payload_bytes, secret):
    """Generate HMAC SHA256 signature for the payload."""
    return hmac.new(
        secret.encode('utf-8'),
        payload_bytes,
        hashlib.sha256
    ).hexdigest()

def send_webhook(event_type, payload, with_signature=True, with_auth=True):
    """Send a webhook request to the relay."""
    # Convert payload to JSON bytes
    payload_json = json.dumps(payload)
    payload_bytes = payload_json.encode('utf-8')
    
    # Prepare headers
    headers = {
        "Content-Type": "application/json",
        "X-Gitea-Event": event_type,
        "X-Gitea-Delivery": "test-delivery-123"
    }
    
    # Add signature if requested
    if with_signature:
        signature = generate_signature(payload_bytes, WEBHOOK_SECRET)
        headers["X-Gitea-Signature"] = signature
        print(f"Generated signature: {signature}")
    
    # Add authorization if requested
    if with_auth:
        headers["Authorization"] = AUTHORIZATION_HEADER
    
    # Send request
    print(f"\nSending {event_type} event to {RELAY_URL}")
    print(f"Headers: {json.dumps(headers, indent=2)}")
    print(f"Payload: {json.dumps(payload, indent=2)}\n")
    
    try:
        response = requests.post(
            RELAY_URL,
            data=payload_bytes,
            headers=headers,
            timeout=10
        )
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        return response
    
    except requests.exceptions.RequestException as e:
        print(f"Error: {e}")
        return None

def main():
    """Main test function."""
    if len(sys.argv) > 1:
        event_type = sys.argv[1]
    else:
        event_type = "push"
    
    # Select payload based on event type
    payloads = {
        "push": SAMPLE_PUSH_EVENT,
        "issues": SAMPLE_ISSUE_EVENT,
        "pull_request": SAMPLE_PR_EVENT
    }
    
    payload = payloads.get(event_type, SAMPLE_PUSH_EVENT)
    
    # Send webhook with signature and auth
    response = send_webhook(event_type, payload)
    
    if response and response.status_code == 200:
        print("\n✅ Webhook sent successfully!")
    else:
        print("\n❌ Webhook failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()
