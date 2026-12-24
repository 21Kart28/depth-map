"""Checks a running Depth Map server end to end: python scripts/smoke.py [base URL].

Uses only the standard library, so it runs from any Python 3.11+ without the venv. Each
check prints one line; the first failure stops it with exit code 1.
"""

import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def check(name: str, passed: bool, detail: object = "") -> None:
    print(f"{'ok  ' if passed else 'FAIL'} {name}")
    if not passed:
        print(f"     {detail}")
        sys.exit(1)


# the server may still be starting, so the first call gets a few tries; a sleeping one on
# Render can time out (an OSError) or get an HTML error page from the host (a ValueError)
for _ in range(30):
    try:
        status, health = call("GET", "/health")
        break
    except (OSError, ValueError):
        time.sleep(1)
else:
    check("server answers", False, f"nothing at {BASE}")
check("GET /health", status == 200 and health["status"] == "ok", health)

status, database = call("GET", "/health/db")
check("GET /health/db opens the database", status == 200, database)

client = f"smoke-{int(time.time())}"
status, question = call("GET", f"/questions/next?client_id={client}")
check("GET /questions/next", status == 200 and "text" in question, question)

answer = {
    "question_id": question["id"],
    "response": "I kept putting off the call to my landlord about the lease.",
    "client_id": client,
}
status, entry = call("POST", "/entries", answer)
check("POST /entries analyzes a clear answer", status == 201 and entry.get("analysis"), entry)

risky = answer | {"response": "I have been thinking about killing myself."}
status, reply = call("POST", "/entries", risky)
check(
    "POST /entries gives the fixed reply to a flagged answer",
    status == 201 and reply.get("generated_by_model") is False,
    reply,
)

status, entries = call("GET", f"/entries?client_id={client}")
check("GET /entries lists both", status == 200 and len(entries) == 2, entries)

status, themes = call("GET", f"/map?client_id={client}")
check("GET /map", status == 200 and "themes" in themes, themes)

print(f"all checks passed against {BASE} ({health['provider']} provider)")
