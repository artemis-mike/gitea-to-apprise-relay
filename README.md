# Gitea to Apprise Relay

A lightweight webhook relay service that receives webhook events from Gitea and forwards them as formatted notifications to Apprise. Perfect for getting real-time notifications about your Gitea repositories via ntfy, Discord, Slack, Telegram, and 70+ other services supported by Apprise.

## Features

- Receives webhook events from Gitea
- Formats events into human-readable notifications
- Forwards to Apprise API for multi-platform delivery
- Optional HMAC signature verification for security
- Optional authorization header validation
- Supports multiple Gitea event types:
  - Push events
  - Issues (opened, closed, etc.)
  - Pull requests
  - Create/delete branches and tags
  - Releases
  - And more

## Quick Start

### Using Docker Compose (Recommended)

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/gitea-to-apprise-relay.git
   cd gitea-to-apprise-relay
   ```

2. Configure environment variables in `docker-compose.yaml`:
   ```yaml
   environment:
     - APPRISE_URL=http://apprise:8000/notify
     - NTFY_URL=ntfys://ntfy.sh/your-topic  # Change this!
     - WEBHOOK_SECRET=your-secret-here       # Optional
     - AUTHORIZATION_HEADER=Bearer token     # Optional
   ```

3. Start the services:
   ```bash
   docker-compose up -d
   ```

4. Configure Gitea webhook:
   - Go to your Gitea repository → Settings → Webhooks
   - Add webhook with URL: `http://your-server:5000/webhook`
   - Set Content Type: `application/json`
   - (Optional) Set Secret to match `WEBHOOK_SECRET`
   - (Optional) Add custom header `Authorization: Bearer token`
   - Select events to trigger
   - Click "Add Webhook"

### Manual Installation

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Set environment variables:
   ```bash
   export APPRISE_URL=http://localhost:8000/notify
   export NTFY_URL=ntfys://ntfy.sh/your-topic
   export WEBHOOK_SECRET=your-secret-here  # Optional
   export AUTHORIZATION_HEADER=Bearer your-token  # Optional
   export PORT=5000
   ```

3. Run the application:
   ```bash
   # Development
   python app.py
   
   # Production
   gunicorn --bind 0.0.0.0:5000 --workers 2 app:app
   ```

## Configuration

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `APPRISE_URL` | Yes | URL of your Apprise API instance (e.g., `http://apprise:8000/notify`) |
| `NTFY_URL` | Yes | Apprise-formatted notification URL (e.g., `ntfys://ntfy.sh/topic`) |
| `WEBHOOK_SECRET` | No | Secret for HMAC signature verification (matches Gitea webhook secret) |
| `AUTHORIZATION_HEADER` | No | Expected value for Authorization header (e.g., `Bearer token123`) |
| `DROP_EVENTS` | No | Comma-separated list of events to drop (e.g., `push,issues:opened,pull_request:synchronize`) |
| `PORT` | No | Port to listen on (default: 5000) |

### Apprise URL Formats

The `NTFY_URL` should be in Apprise's URL format. Examples:

- **ntfy.sh**: `ntfys://ntfy.sh/your-topic`
- **Self-hosted ntfy**: `ntfys://user:pass@your-server.com/topic`
- **Discord**: `discord://webhook_id/webhook_token`
- **Slack**: `slack://token_a/token_b/token_c`
- **Telegram**: `tgram://bot_token/chat_id`

See [Apprise documentation](https://github.com/caronc/apprise) for more URL formats.

### Filtering Events

You can configure which Gitea events to drop (not forward) using the `DROP_EVENTS` environment variable.

**Format**: Comma-separated list of events in the format `event_type` or `event_type:action`

**Examples**:
- Drop all push events: `DROP_EVENTS=push`
- Drop specific actions: `DROP_EVENTS=issues:opened,pull_request:synchronize`
- Drop multiple event types: `DROP_EVENTS=push,create,delete`
- Mix both formats: `DROP_EVENTS=push,issues:opened,pull_request:closed,release`

**Common use cases**:
```bash
# Drop noisy events
DROP_EVENTS="pull_request:synchronize,issues:edited"

# Only get important events (drop everything else - configure Gitea to send only what you want)
# Or drop specific noisy events:
DROP_EVENTS="push,create,delete"

# Drop specific issue actions
DROP_EVENTS="issues:assigned,issues:labeled,issues:milestoned"
```

When an event is dropped:
- It returns HTTP 200 with status "dropped"
- The event is logged but not forwarded to Apprise
- Gitea will show the webhook delivery as successful


## API Endpoints

### POST /webhook
Receives webhook events from Gitea.

**Headers:**
- `Content-Type: application/json` (required)
- `X-Gitea-Event: <event-type>` (required)
- `X-Gitea-Signature: <hmac-signature>` (if `WEBHOOK_SECRET` is set)
- `Authorization: <token>` (if `AUTHORIZATION_HEADER` is set)

**Response:**
```json
{
  "status": "success",
  "event": "push",
  "delivery_id": "abc123"
}
```

### GET /health
Health check endpoint.

**Response:**
```json
{
  "status": "healthy"
}
```

### GET /
Service information endpoint.

**Response:**
```json
{
  "service": "Gitea to Apprise Relay",
  "endpoints": {
    "webhook": "/webhook (POST)",
    "health": "/health (GET)"
  },
  "configured": {
    "apprise_url": true,
    "ntfy_url": true,
    "webhook_secret": false,
    "authorization": false
  }
}
```

## Testing

### Using the Test Script

The included `test_webhook.py` script sends properly signed webhook requests:

```bash
# Install dependencies
pip install requests

# Test push event
python test_webhook.py push

# Test issue event
python test_webhook.py issues

# Test pull request event
python test_webhook.py pull_request
```

### Testing Without Authentication

For quick testing without signature verification:

```bash
# Start test environment (no auth required)
docker-compose -f docker-compose.test.yaml up -d

# Send test webhook
curl -X POST http://localhost:5000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Gitea-Event: push" \
  -d '{
    "repository": {"full_name": "test/repo"},
    "sender": {"username": "testuser"},
    "ref": "refs/heads/main",
    "commits": [{"message": "Test commit"}]
  }'
```

### Testing With Authentication

```bash
# Generate HMAC signature
SECRET="your-secret-here"
PAYLOAD='{"repository":{"full_name":"test/repo"},"sender":{"username":"testuser"},"ref":"refs/heads/main","commits":[{"message":"Test"}]}'
SIGNATURE=$(echo -n "$PAYLOAD" | openssl dgst -sha256 -hmac "$SECRET" | cut -d' ' -f2)

# Send signed request
curl -X POST http://localhost:5000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Gitea-Event: push" \
  -H "X-Gitea-Signature: $SIGNATURE" \
  -H "Authorization: Bearer your-token-here" \
  -d "$PAYLOAD"
```

## Security

### HMAC Signature Verification

Enable webhook signature verification by setting `WEBHOOK_SECRET`:

1. Set `WEBHOOK_SECRET` environment variable
2. Configure the same secret in Gitea webhook settings
3. The relay will verify the `X-Gitea-Signature` header

### Authorization Header

Add an extra layer of security with authorization headers:

1. Set `AUTHORIZATION_HEADER` (e.g., `Bearer my-secret-token`)
2. Configure custom header in Gitea webhook: `Authorization: Bearer my-secret-token`
3. The relay will verify this header on every request

### Recommendations

- Always use HTTPS in production
- Use strong, random secrets for `WEBHOOK_SECRET`
- Use strong, random tokens for `AUTHORIZATION_HEADER`
- Run the container as non-root user (default in provided Dockerfile)
- Keep dependencies updated

## Development

### Project Structure

```
.
├── app.py                      # Main Flask application
├── requirements.txt            # Python dependencies
├── Dockerfile                  # Production container image
├── docker-compose.yaml         # Production compose file (with auth)
├── docker-compose.test.yaml    # Test compose file (no auth)
├── test_webhook.py             # Webhook testing script
└── README.md                   # This file
```

### Running Locally

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export APPRISE_URL=http://localhost:8000/notify
export NTFY_URL=ntfys://ntfy.sh/test-topic

# Run in development mode
python app.py
```

### Building Docker Image

```bash
# Build
docker build -t gitea-apprise-relay .

# Run
docker run -p 5000:5000 \
  -e APPRISE_URL=http://apprise:8000/notify \
  -e NTFY_URL=ntfys://ntfy.sh/topic \
  gitea-apprise-relay
```

## Supported Event Types

The relay formats the following Gitea event types:

| Event Type | Description | Notification Format |
|------------|-------------|---------------------|
| `push` | Commits pushed to repository | Shows branch, commit count, and latest commit message |
| `issues` | Issue opened, closed, etc. | Shows action, issue number, and title |
| `pull_request` | PR opened, merged, etc. | Shows action, PR number, and title |
| `create` | Branch or tag created | Shows what was created |
| `delete` | Branch or tag deleted | Shows what was deleted |
| `release` | Release published | Shows release tag |
| Other events | Generic handler | Shows event type and sender |

## Troubleshooting

### "Invalid signature" error

- Verify `WEBHOOK_SECRET` matches between relay and Gitea
- Use `test_webhook.py` to send properly signed requests
- Or use `docker-compose.test.yaml` to disable signature verification for testing

### "NTFY_URL not configured" error

- Ensure `NTFY_URL` environment variable is set
- Verify the URL format is correct for Apprise

### "Failed to forward to Apprise" error

- Check that Apprise container is running: `docker-compose ps`
- Verify `APPRISE_URL` is accessible from relay container
- Check Apprise logs: `docker-compose logs apprise`

### Notifications not received

- Test the Apprise notification URL directly
- Check relay logs: `docker-compose logs relay`
- Verify the `NTFY_URL` format is correct
- Test with a known-working Apprise URL

## License

MIT License - see LICENSE file for details

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Related Projects

- [Gitea](https://gitea.io/) - Self-hosted Git service
- [Apprise](https://github.com/caronc/apprise) - Multi-platform notification library
- [ntfy](https://ntfy.sh/) - Simple pub-sub notification service
