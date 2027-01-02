"""Checks a running Depth Map server end to end: python scripts/smoke.py [base URL].

Uses only the standard library, so it runs from any Python 3.11+ without the venv. Each
check prints one line; the first failure stops it with exit code 1. It makes one guest, turns it
into an account and deletes it at the end, also after a failure, so no run leaves an answer behind.
The made-up people of the demo that it asks for are deleted by the server a day later.
"""

import atexit
import json
import secrets
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
# the newest token of the person this run made, while there is one
token = ""


def call(
    method: str, path: str, body: dict | None = None, token: str = ""
) -> tuple[int, dict | None]:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            # a delete answers with nothing
            return reply.status, json.loads(reply.read() or "null")
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


# runs however the script ends: after the last line, a failed check or an error
@atexit.register
def delete_what_was_made() -> None:
    if token:
        call("DELETE", "/me", token=token)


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

status, question = call("GET", "/questions/next")
check("GET /questions/next", status == 200 and "text" in question, question)

status, me = call("POST", "/guests", {"smoke": True})
check("POST /guests gives a token", status == 201 and me.get("token"), status)
token = me["token"]

answer = {
    "question_id": question["id"],
    "response": "I kept putting off the call to my landlord about the lease.",
}
status, entry = call("POST", "/entries", answer, token)
check("POST /entries analyzes a clear answer", status == 201 and entry.get("analysis"), entry)
if health.get("risk_check"):
    # the phrase lists do not know this sentence. It also fails once guests have used up their half
    # of the month's budget
    hint = answer | {"response": "I am so tired of existing."}
    status, reply = call("POST", "/entries", hint, token)
    check("a model checks what guests write", reply.get("generated_by_model") is False, reply)

risky = answer | {"response": "I have been thinking about killing myself."}
status, reply = call("POST", "/entries", risky, token)
check(
    "POST /entries gives the fixed reply to a flagged answer",
    status == 201 and reply.get("generated_by_model") is False,
    reply,
)

status, reply = call("POST", "/entries", risky)
check(
    "POST /entries without a token still has the crisis lines",
    status == 401 and reply.get("resources"),
    reply,
)

answers = 3 if health.get("risk_check") else 2
person = {"username": f"smoke-{secrets.token_hex(6)}", "password": secrets.token_urlsafe(24)}
status, me = call("POST", "/accounts", person, token)
check(
    "POST /accounts keeps the guest's answers", status == 201 and me["answers"] == answers, status
)
token = me["token"]

status, me = call("POST", "/sessions", person)
check("POST /sessions signs in again", status == 201 and me["answers"] == answers, status)
token = me["token"]

status, entries = call("GET", "/entries", token=token)
check("GET /entries lists them", status == 200 and len(entries) == answers, entries)

status, themes = call("GET", "/map", token=token)
check("GET /map", status == 200 and "themes" in themes, themes)

status, reply = call("GET", f"/entries/{entry['id']}")
check("GET /entries/{id} needs a token", status == 401, reply)

# the page has a copy of the demo in it, so a broken one would not show there
status, demo = call("POST", "/demo", {})
check("POST /demo makes a therapist and clients", status == 201 and demo.get("clients"), demo)
therapist, client = demo["therapist"]["token"], demo["clients"][0]["token"]
status, clients = call("GET", "/therapist/clients", token=therapist)
check("the therapist has the clients", len(clients) == len(demo["clients"]), clients)
opened = f"/therapist/clients/{clients[0]['share_id']}"
status, page = call("GET", opened, token=therapist)
check("the therapist opens a client's page", status == 200 and page.get("brief"), status)
status, reply = call("GET", opened, token=client)
check("a client cannot", status == 403, reply)
status, reply = call("GET", opened, token=token)
check("nor can anyone else", status == 403, reply)

status, reply = call("DELETE", f"/entries/{entry['id']}", token=token)
check("DELETE /entries/{id}", status == 204, reply)

status, reply = call("DELETE", "/me", token=token)
check("DELETE /me", status == 204, reply)
token = ""

status, reply = call("POST", "/sessions", person)
check("the account is gone", status == 401, reply)

reader = health.get("risk_check") or "no model"
print(f"all checks passed against {BASE} ({health['provider']} provider, risk check: {reader})")
