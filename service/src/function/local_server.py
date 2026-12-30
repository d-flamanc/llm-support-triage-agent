"""Run the app on a local URL, with Swagger.

    uv run src/function/local_server.py            # http://127.0.0.1:9000 · docs at /docs · real model (needs the key)
    PROVIDER=fake uv run src/function/local_server.py

Then, in another terminal:
    curl -s -X POST http://127.0.0.1:9000/triage -H 'content-type: application/json' -d @src/function/sample-event-body.json

Same app the deploy script ships. What it does not reproduce: the cold start, the time
limit, and the network. Those are what the deployed function is for.
"""
from __future__ import annotations

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

if __name__ == "__main__":
    import uvicorn
    # Local runs need no token: the deployed function enforces TRIAGE_API_TOKEN; here it is cleared before
    # the app loads .env (load_dotenv never overrides a variable that is already set).
    os.environ["TRIAGE_API_TOKEN"] = ""
    port = int(os.environ.get("PORT", "9000"))
    print(f"provider: {os.environ.get('PROVIDER', 'gemini')} · try it at http://127.0.0.1:{port}/docs")
    uvicorn.run("src.function.app:app", host="127.0.0.1", port=port, log_level="warning")
