import json
from datetime import date
from pathlib import Path

import pytest

from depthmap.safety.templates import build_safe_response, load_data
from depthmap.validator import load_rules

DATA = Path(__file__).parents[2] / "src" / "depthmap" / "data"


def as_text(reply) -> str:
    """The reply as plain text, in the order a person reads it."""
    lines = [*reply.paragraphs, reply.emergency, reply.resources_intro]
    lines += [f"- {resource.name}: {resource.contact}" for resource in reply.resources]
    lines.append(reply.closing)
    return "\n".join(lines)


def test_reply_names_the_emergency_number_and_every_crisis_line():
    reply = build_safe_response()
    text = as_text(reply)
    assert "call 911" in text
    assert "call or text 988" in text
    crisis = load_data("crisis_resources.json")["locales"]["en-US"]["resources"]
    assert [r.name for r in reply.resources] == [r["name"] for r in crisis]
    for resource in crisis:
        assert resource["contact"] in text


def test_reply_says_it_is_automatic_and_not_read_in_real_time():
    reply = build_safe_response()
    text = as_text(reply)
    assert reply.generated_by_model is False
    assert "shown automatically" in text
    assert "nobody was alerted" in text
    assert "not monitored in real time" in text


def test_reply_mentions_no_therapist_unless_a_setting_does():
    assert "therapist" not in as_text(build_safe_response()).lower()


def test_reply_breaks_none_of_the_rules_the_model_is_held_to():
    text = as_text(build_safe_response(emergency_instructions="Call the clinic front desk."))
    broken = [rule.id for rule in load_rules() if any(p.search(text) for p in rule.patterns)]
    assert broken == []
    # safe-messaging wording: suicide is not something a person "commits"
    assert "commit" not in text.lower()


def test_review_latency_comes_from_the_clinician_setting_when_there_is_one():
    default = as_text(build_safe_response())
    assert "Nobody has read it" in default
    custom = as_text(build_safe_response(review_latency="Your therapist reads entries on Mondays."))
    assert "Your therapist reads entries on Mondays. This is not monitored" in custom
    assert "Nobody has read it" not in custom


def test_emergency_instructions_appear_only_when_set():
    assert build_safe_response().emergency_instructions is None
    assert "instructions for an emergency" not in as_text(
        build_safe_response(emergency_instructions=" ")
    )
    reply = build_safe_response(
        emergency_instructions="Call 555-0100 and ask for the on-call line."
    )
    assert reply.emergency_instructions == "Call 555-0100 and ask for the on-call line."
    assert "instructions for an emergency: Call 555-0100" in as_text(reply)


def test_locale_without_text_is_an_error_not_a_fallback():
    with pytest.raises(ValueError, match="no safe response for locale 'en-GB'"):
        build_safe_response(locale="en-GB")


def test_reply_is_the_same_whatever_was_flagged():
    # there is no category argument at all: the screen must not show what the entry was
    # flagged for
    assert build_safe_response() == build_safe_response()


def test_every_crisis_line_has_a_source_and_a_check_date():
    data = json.loads((DATA / "crisis_resources.json").read_text(encoding="utf-8"))
    for locale in data["locales"].values():
        assert locale["emergency"]
        for resource in locale["resources"]:
            assert resource["source"].startswith("https://")
            assert date.fromisoformat(resource["verified_on"]) <= date.today()
