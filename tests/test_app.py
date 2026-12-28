#!/usr/bin/env python3
"""
Comprehensive test suite for the Gitea to Apprise Webhook Relay.
"""

import pytest
import json
import hmac
import hashlib
import os
import sys
from unittest.mock import patch, Mock

# Add source directory to path to import the script
# We use the absolute path to ensure it works regardless of where pytest is run
source_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../source'))
sys.path.append(source_path)

from app import app, verify_signature, verify_authorization, format_notification

@pytest.fixture
def client():
    """Create a test client for the Flask app."""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set up environment variables for testing."""
    monkeypatch.setenv("APPRISE_URL", "http://test-apprise:8000/notify")
    monkeypatch.setenv("NTFY_URL", "ntfys://test:pass@example.com/test")
    monkeypatch.setenv("WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("AUTHORIZATION_HEADER", "Bearer test-token")


class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    def test_health_endpoint_returns_200(self, client):
        """Test that health endpoint returns 200 OK."""
        response = client.get('/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'healthy'


class TestRootEndpoint:
    """Tests for the / endpoint."""

    def test_root_endpoint_returns_service_info(self, client):
        """Test that root endpoint returns service information."""
        response = client.get('/')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['service'] == 'Gitea to Apprise Relay'
        assert 'endpoints' in data
        assert 'configured' in data


class TestVerifySignature:
    """Tests for signature verification."""

    def test_verify_signature_with_no_secret(self, monkeypatch):
        """Test that verification passes when no secret is configured."""
        monkeypatch.setenv("WEBHOOK_SECRET", "")
        # Need to reload the module to pick up the new env var
        with patch('app.WEBHOOK_SECRET', ''):
            assert verify_signature(b"test payload", "any-signature") is True

    def test_verify_signature_with_correct_signature(self, monkeypatch):
        """Test that verification passes with correct signature."""
        secret = "test-secret"
        payload = b"test payload"
        expected = hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        
        with patch('app.WEBHOOK_SECRET', secret):
            assert verify_signature(payload, expected) is True

    def test_verify_signature_with_incorrect_signature(self, monkeypatch):
        """Test that verification fails with incorrect signature."""
        with patch('app.WEBHOOK_SECRET', 'test-secret'):
            assert verify_signature(b"test payload", "wrong-signature") is False


class TestVerifyAuthorization:
    """Tests for authorization verification."""

    def test_verify_authorization_with_no_header_configured(self):
        """Test that verification passes when no auth is configured."""
        with patch('app.AUTHORIZATION_HEADER', ''):
            assert verify_authorization("any-header") is True

    def test_verify_authorization_with_correct_header(self):
        """Test that verification passes with correct auth header."""
        with patch('app.AUTHORIZATION_HEADER', 'Bearer test-token'):
            assert verify_authorization("Bearer test-token") is True

    def test_verify_authorization_with_incorrect_header(self):
        """Test that verification fails with incorrect auth header."""
        with patch('app.AUTHORIZATION_HEADER', 'Bearer test-token'):
            assert verify_authorization("Bearer wrong-token") is False


class TestFormatNotification:
    """Tests for notification formatting."""

    def test_format_push_notification(self):
        """Test formatting of push event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "refs/heads/main",
            "commits": [
                {"message": "Test commit\nDetails"}
            ]
        }
        result = format_notification("push", event_data)
        assert "🔨 Push to test/repo" in result
        assert "testuser pushed 1 commit(s) to main" in result
        assert "Test commit" in result

    def test_format_issues_notification(self):
        """Test formatting of issues event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "action": "opened",
            "issue": {
                "number": 42,
                "title": "Test issue"
            }
        }
        result = format_notification("issues", event_data)
        assert "📝 Issue opened in test/repo" in result
        assert "testuser opened issue #42" in result

    def test_format_pull_request_notification(self):
        """Test formatting of pull request event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "action": "opened",
            "pull_request": {
                "number": 10,
                "title": "Test PR"
            }
        }
        result = format_notification("pull_request", event_data)
        assert "🔀 Pull request opened in test/repo" in result
        assert "testuser opened PR #10" in result

    def test_format_create_notification(self):
        """Test formatting of create event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "feature-branch",
            "ref_type": "branch"
        }
        result = format_notification("create", event_data)
        assert "🌱 New branch in test/repo" in result
        assert "testuser created branch 'feature-branch'" in result

    def test_format_delete_notification(self):
        """Test formatting of delete event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "old-branch",
            "ref_type": "branch"
        }
        result = format_notification("delete", event_data)
        assert "🗑️ Deleted branch in test/repo" in result
        assert "testuser deleted branch 'old-branch'" in result

    def test_format_release_notification(self):
        """Test formatting of release event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "action": "published",
            "release": {
                "tag_name": "v1.0.0"
            }
        }
        result = format_notification("release", event_data)
        assert "🚀 Release published in test/repo" in result
        assert "testuser published release v1.0.0" in result

    def test_format_unknown_notification(self):
        """Test formatting of unknown event notification."""
        event_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"}
        }
        result = format_notification("unknown_event", event_data)
        assert "🔔 unknown_event in test/repo" in result
        assert "testuser triggered unknown_event event" in result

    def test_format_notification_with_error(self):
        """Test that formatting handles missing fields gracefully."""
        event_data = {}  # Missing required fields
        result = format_notification("push", event_data)
        # Should use defaults for missing fields
        assert "🔨 Push to Unknown" in result
        assert "Unknown pushed 0 commit(s) to" in result


class TestWebhookEndpoint:
    """Tests for the /webhook endpoint."""

    def test_webhook_requires_post_method(self, client):
        """Test that webhook endpoint only accepts POST requests."""
        response = client.get('/webhook')
        assert response.status_code == 405  # Method Not Allowed

    def test_webhook_rejects_invalid_authorization(self, client):
        """Test that webhook rejects invalid authorization header."""
        with patch('app.AUTHORIZATION_HEADER', 'Bearer valid-token'):
            response = client.post(
                '/webhook',
                data=json.dumps({}),
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': 'Bearer invalid-token'
                }
            )
            assert response.status_code == 401
            data = json.loads(response.data)
            assert data['error'] == 'Unauthorized'

    def test_webhook_rejects_invalid_signature(self, client):
        """Test that webhook rejects invalid signature."""
        payload = json.dumps({"test": "data"})
        
        with patch('app.WEBHOOK_SECRET', 'test-secret'), \
             patch('app.AUTHORIZATION_HEADER', ''):
            response = client.post(
                '/webhook',
                data=payload,
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Signature': 'invalid-signature',
                    'X-Gitea-Event': 'push'
                }
            )
            assert response.status_code == 401
            data = json.loads(response.data)
            assert data['error'] == 'Invalid signature'

    def test_webhook_rejects_invalid_json(self, client):
        """Test that webhook rejects invalid JSON payload."""
        with patch('app.WEBHOOK_SECRET', ''), \
             patch('app.AUTHORIZATION_HEADER', ''):
            response = client.post(
                '/webhook',
                data='invalid json',
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Event': 'push'
                }
            )
            assert response.status_code == 400
            data = json.loads(response.data)
            assert data['error'] == 'Invalid JSON'

    def test_webhook_fails_without_ntfy_url(self, client):
        """Test that webhook fails when NTFY_URL is not configured."""
        payload = json.dumps({
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "refs/heads/main",
            "commits": []
        })
        
        with patch('app.WEBHOOK_SECRET', ''), \
             patch('app.AUTHORIZATION_HEADER', ''), \
             patch('app.NTFY_URL', ''):
            response = client.post(
                '/webhook',
                data=payload,
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Event': 'push'
                }
            )
            assert response.status_code == 500
            data = json.loads(response.data)
            assert data['error'] == 'NTFY_URL not configured'

    @patch('app.requests.post')
    def test_webhook_success_with_valid_payload(self, mock_post, client):
        """Test that webhook successfully processes valid payload."""
        payload = json.dumps({
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "refs/heads/main",
            "commits": [{"message": "Test commit"}]
        })
        
        # Mock successful Apprise response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        with patch('app.WEBHOOK_SECRET', ''), \
             patch('app.AUTHORIZATION_HEADER', ''), \
             patch('app.APPRISE_URL', 'http://test:8000/notify'), \
             patch('app.NTFY_URL', 'ntfys://test'):
            response = client.post(
                '/webhook',
                data=payload,
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Event': 'push',
                    'X-Gitea-Delivery': 'test-123'
                }
            )
            
            assert response.status_code == 200
            data = json.loads(response.data)
            assert data['status'] == 'success'
            assert data['event'] == 'push'
            assert data['delivery_id'] == 'test-123'
            
            # Verify Apprise was called
            assert mock_post.called

    @patch('app.requests.post')
    def test_webhook_handles_apprise_failure(self, mock_post, client):
        """Test that webhook handles Apprise communication failure."""
        payload = json.dumps({
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "refs/heads/main",
            "commits": []
        })
        
        # Mock failed Apprise response
        mock_post.side_effect = Exception("Connection error")
        
        with patch('app.WEBHOOK_SECRET', ''), \
             patch('app.AUTHORIZATION_HEADER', ''), \
             patch('app.APPRISE_URL', 'http://test:8000/notify'), \
             patch('app.NTFY_URL', 'ntfys://test'):
            response = client.post(
                '/webhook',
                data=payload,
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Event': 'push'
                }
            )
            
            assert response.status_code == 502
            data = json.loads(response.data)
            assert data['error'] == 'Failed to forward notification'

    @patch('app.requests.post')
    def test_webhook_with_valid_signature(self, mock_post, client):
        """Test that webhook accepts valid signature."""
        secret = "test-secret"
        payload_data = {
            "repository": {"full_name": "test/repo"},
            "sender": {"username": "testuser"},
            "ref": "refs/heads/main",
            "commits": []
        }
        payload = json.dumps(payload_data)
        payload_bytes = payload.encode('utf-8')
        
        # Generate valid signature
        signature = hmac.new(
            secret.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        
        # Mock successful Apprise response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        with patch('app.WEBHOOK_SECRET', secret), \
             patch('app.AUTHORIZATION_HEADER', ''), \
             patch('app.APPRISE_URL', 'http://test:8000/notify'), \
             patch('app.NTFY_URL', 'ntfys://test'):
            response = client.post(
                '/webhook',
                data=payload_bytes,
                headers={
                    'Content-Type': 'application/json',
                    'X-Gitea-Event': 'push',
                    'X-Gitea-Signature': signature
                }
            )
            
            assert response.status_code == 200


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
