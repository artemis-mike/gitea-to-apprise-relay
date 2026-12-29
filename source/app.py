#!/usr/bin/env python3
"""
Gitea to Apprise Webhook Relay

Receives webhook events from Gitea and forwards them to an Apprise instance.
"""

import os
import json
import hmac
import hashlib
from flask import Flask, request, jsonify
import requests

app = Flask(__name__)

# Configuration from environment variables
APPRISE_URL = os.getenv("APPRISE_URL")
NTFY_URL = os.getenv("NTFY_URL")  # e.g., ntfys://<user>:<password>@<url>/<topic>
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")  # Optional: Gitea webhook secret for validation
AUTHORIZATION_HEADER = os.getenv("AUTHORIZATION_HEADER", "")  # Optional: Expected authorization header value
DROP_EVENTS = os.getenv("DROP_EVENTS", "")  # Optional: Comma-separated list of events to drop (e.g., "push,issues:opened")

def parse_drop_events(drop_events_str):
    """
    Parse DROP_EVENTS configuration into a set of tuples.
    Format: "event_type" or "event_type:action"
    Examples:
      - "push" - drops all push events
      - "issues:opened" - drops only issue opened events
      - "push,issues:opened,pull_request:closed" - drops multiple specific events
    """
    if not drop_events_str:
        return set()
    
    drop_set = set()
    for item in drop_events_str.split(","):
        item = item.strip()
        if not item:
            continue
        
        if ":" in item:
            # Event type with specific action
            parts = item.split(":", 1)
            drop_set.add((parts[0].strip(), parts[1].strip()))
        else:
            # Event type only (drop all actions)
            drop_set.add((item.strip(), None))
    
    return drop_set

# Parse dropped events configuration
DROPPED_EVENTS = parse_drop_events(DROP_EVENTS)

def should_drop_event(event_type, event_data):
    """
    Check if an event should be dropped based on configuration.
    Returns True if the event should be dropped, False otherwise.
    """
    if not DROPPED_EVENTS:
        return False
    
    # Get the action from the event data if available
    action = event_data.get("action", "")
    
    # Check if event type with specific action should be dropped
    if action and (event_type, action) in DROPPED_EVENTS:
        return True
    
    # Check if entire event type should be dropped
    if (event_type, None) in DROPPED_EVENTS:
        return True
    
    return False

def verify_signature(payload, signature):
    """Verify HMAC signature from Gitea webhook."""
    if not WEBHOOK_SECRET:
        return True  # Skip verification if no secret configured
    
    expected = hmac.new(
        WEBHOOK_SECRET.encode('utf-8'),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(expected, signature)

def verify_authorization(auth_header):
    """Verify authorization header if configured."""
    if not AUTHORIZATION_HEADER:
        return True  # Skip verification if no auth configured
    
    return auth_header == AUTHORIZATION_HEADER

def format_notification(event_type, event_data):
    """Format webhook data into a notification message."""
    try:
        repo_name = event_data.get("repository", {}).get("full_name", "Unknown")
        sender = event_data.get("sender", {}).get("username", "Unknown")
        
        # Format message based on event type
        if event_type == "push":
            ref = event_data.get("ref", "").replace("refs/heads/", "")
            commits = event_data.get("commits", [])
            commit_count = len(commits)
            
            title = f"🔨 Push to {repo_name}"
            body = f"{sender} pushed {commit_count} commit(s) to {ref}"
            
            if commits:
                latest_commit = commits[-1]
                commit_msg = latest_commit.get("message", "").split("\n")[0]
                body += f"\n\nLatest: {commit_msg}"
        
        elif event_type == "issues":
            action = event_data.get("action", "")
            issue = event_data.get("issue", {})
            issue_num = issue.get("number", "")
            issue_title = issue.get("title", "")
            
            title = f"📝 Issue {action} in {repo_name}"
            body = f"{sender} {action} issue #{issue_num}: {issue_title}"
        
        elif event_type == "pull_request":
            action = event_data.get("action", "")
            pr = event_data.get("pull_request", {})
            pr_num = pr.get("number", "")
            pr_title = pr.get("title", "")
            
            title = f"🔀 Pull request {action} in {repo_name}"
            body = f"{sender} {action} PR #{pr_num}: {pr_title}"
        
        elif event_type == "create":
            ref = event_data.get("ref", "")
            ref_type = event_data.get("ref_type", "")
            
            title = f"🌱 New {ref_type} in {repo_name}"
            body = f"{sender} created {ref_type} '{ref}'"
        
        elif event_type == "delete":
            ref = event_data.get("ref", "")
            ref_type = event_data.get("ref_type", "")
            
            title = f"🗑️ Deleted {ref_type} in {repo_name}"
            body = f"{sender} deleted {ref_type} '{ref}'"
        
        elif event_type == "release":
            action = event_data.get("action", "")
            release = event_data.get("release", {})
            tag = release.get("tag_name", "")
            
            title = f"🚀 Release {action} in {repo_name}"
            body = f"{sender} {action} release {tag}"
        
        else:
            title = f"🔔 {event_type} in {repo_name}"
            body = f"{sender} triggered {event_type} event"
        
        return f"{title}\n{body}"
    
    except Exception as e:
        app.logger.error(f"Error formatting notification: {e}")
        return f"Webhook event: {event_type}"

@app.route("/webhook", methods=["POST"])
def webhook():
    """Handle incoming Gitea webhook."""
    
    # Verify authorization header if configured
    auth_header = request.headers.get("Authorization", "")
    if not verify_authorization(auth_header):
        app.logger.warning("Invalid authorization header")
        return jsonify({"error": "Unauthorized"}), 401
    
    # Get signature for verification
    signature = request.headers.get("X-Gitea-Signature", "")
    
    # Verify signature if secret is configured
    payload = request.get_data()
    if not verify_signature(payload, signature):
        app.logger.warning("Invalid signature")
        return jsonify({"error": "Invalid signature"}), 401
    
    # Extract event information
    event_type = request.headers.get("X-Gitea-Event", "unknown")
    event_subtype = request.headers.get("X-Gitea-Event-Type", "")
    delivery_id = request.headers.get("X-Gitea-Delivery", "")
    
    app.logger.info(f"Received {event_type} event (delivery: {delivery_id})")
    
    # Parse JSON payload
    try:
        event_data = request.get_json()
    except Exception as e:
        app.logger.error(f"Failed to parse JSON: {e}")
        return jsonify({"error": "Invalid JSON"}), 400
    
    # Check if event should be dropped
    if should_drop_event(event_type, event_data):
        action = event_data.get("action", "")
        event_desc = f"{event_type}:{action}" if action else event_type
        app.logger.info(f"Dropping event {event_desc} (delivery: {delivery_id})")
        return jsonify({
            "status": "dropped",
            "event": event_type,
            "action": action,
            "delivery_id": delivery_id,
            "reason": "Event configured to be dropped"
        }), 200
    
    # Format notification message
    message = format_notification(event_type, event_data)
    
    # Send to Apprise
    try:
        if not NTFY_URL:
            app.logger.error("NTFY_URL not configured")
            return jsonify({"error": "NTFY_URL not configured"}), 500
        
        apprise_payload = {
            "urls": [NTFY_URL],
            "body": message
        }
        
        response = requests.post(
            APPRISE_URL,
            json=apprise_payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        
        response.raise_for_status()
        app.logger.info(f"Successfully forwarded to Apprise (status: {response.status_code})")
        
        return jsonify({
            "status": "success",
            "event": event_type,
            "delivery_id": delivery_id
        }), 200
    
    except Exception as e:
        app.logger.error(f"Failed to forward to Apprise: {e}")
        return jsonify({"error": "Failed to forward notification"}), 502

@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({"status": "healthy"}), 200

@app.route("/", methods=["GET"])
def index():
    """Root endpoint with basic info."""
    return jsonify({
        "service": "Gitea to Apprise Relay",
        "endpoints": {
            "webhook": "/webhook (POST)",
            "health": "/health (GET)"
        },
        "configured": {
            "apprise_url": bool(APPRISE_URL),
            "ntfy_url": bool(NTFY_URL),
            "webhook_secret": bool(WEBHOOK_SECRET),
            "authorization": bool(AUTHORIZATION_HEADER),
            "drop_events": DROP_EVENTS if DROP_EVENTS else None
        }
    }), 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
