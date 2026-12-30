#!/usr/bin/env bash
# One request to the deployed API, with curl. No signature: the URL is public, the token is the key.
#   ./call.sh               the sample ticket, to the API deploy.sh saved in .env
#   ./call.sh body.json     another ticket
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
: "${TRIAGE_API_URL:?run ./deploy.sh first, or set TRIAGE_API_URL}"
curl -s -X POST "$TRIAGE_API_URL" -H "x-api-token: ${TRIAGE_API_TOKEN:-}" -H 'content-type: application/json' \
  -d @"${1:-src/function/sample-event-body.json}" -w '\n%{http_code} in %{time_total}s\n'
