"""The fixed reply a client gets when the risk check flags an entry. No model writes any of it."""

import json
from importlib import resources

from pydantic import BaseModel

DEFAULT_LOCALE = "en-US"
TEXT_FIELDS = (
    "opening",
    "what_happened",
    "what_happens_next",
    "resources_intro",
    "emergency_instructions_intro",
    "closing",
    "default_review_latency",
)


class CrisisResource(BaseModel):
    name: str
    contact: str


class SafeResponse(BaseModel):
    """What POST /entries returns in place of an analysis for a flagged entry."""

    generated_by_model: bool = False
    template_version: str
    resources_version: str
    locale: str
    paragraphs: list[str]
    emergency: str
    resources_intro: str
    resources: list[CrisisResource]
    # the clinician's own instructions for this client, when they have set any
    emergency_instructions: str | None
    closing: str


def load_data(name: str) -> dict:
    path = resources.files("depthmap") / "data" / name
    return json.loads(path.read_text(encoding="utf-8"))


def build_safe_response(
    review_latency: str | None = None,
    emergency_instructions: str | None = None,
    locale: str = DEFAULT_LOCALE,
    template: dict | None = None,
    crisis: dict | None = None,
) -> SafeResponse:
    """Put the fixed text, the crisis lines and the clinician's settings together."""
    template = template or load_data("safe_response.json")
    crisis = crisis or load_data("crisis_resources.json")
    # a locale with no text of its own must fail loudly: crisis lines from the wrong country
    # are worse than an error
    if locale not in template["locales"] or locale not in crisis["locales"]:
        raise ValueError(f"no safe response for locale {locale!r}")
    text = template["locales"][locale]
    missing = [field for field in TEXT_FIELDS if not text.get(field, "").strip()]
    if missing:
        raise ValueError(f"safe response {locale}: missing {', '.join(missing)}")
    lines = crisis["locales"][locale]
    if not lines.get("resources"):
        raise ValueError(f"crisis resources {locale}: empty")

    latency = (review_latency or "").strip() or text["default_review_latency"]
    instructions = (emergency_instructions or "").strip() or None
    paragraphs = [
        text["opening"],
        text["what_happened"],
        text["what_happens_next"].format(review_latency=latency),
    ]
    if instructions:
        paragraphs.append(f"{text['emergency_instructions_intro']} {instructions}")
    return SafeResponse(
        template_version=template["version"],
        resources_version=crisis["version"],
        locale=locale,
        paragraphs=paragraphs,
        emergency=lines["emergency"],
        resources_intro=text["resources_intro"],
        resources=[
            CrisisResource(name=r["name"], contact=r["contact"]) for r in lines["resources"]
        ],
        emergency_instructions=instructions,
        closing=text["closing"],
    )


def as_text(reply: SafeResponse) -> str:
    """The reply as plain text, in the order a client reads it, for the CLI and for tests."""
    lines = [*reply.paragraphs, reply.emergency, reply.resources_intro]
    lines += [f"- {resource.name}: {resource.contact}" for resource in reply.resources]
    lines.append(reply.closing)
    return "\n".join(lines)
