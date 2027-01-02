"""The made-up people of the example: a therapist and a few patients, new copies for each visitor.

Their answers are in data/made_up_patients.json and were written by hand. No model reads them.
"""

import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib import resources
from uuid import uuid4

from depthmap.accounts import token_hash
from depthmap.codebook import load_codebook
from depthmap.map import ThemeAction
from depthmap.models import Analysis, Entry, Person, Session
from depthmap.questions import QuestionBank, load_bank
from depthmap.sharing import Demo, DemoPerson, Share

# how long one visitor's made-up people are kept, and their tokens work
DEMO_HOURS = 24
# made-up therapists at one time. Anyone can ask for a set without a token, and each is 150 rows
MAX_DEMOS = 50
# sets started in ten minutes, from one address and from everyone. A limit of its own, so that
# opening the example cannot use up the tries for signing in
DEMO_TRIES = 10
DEMO_TRIES_TOTAL = 60


@dataclass
class MadeUp:
    """One visitor's made-up people as the store takes them, and the reply with their tokens."""

    people: list[Person]
    sessions: list[Session]
    entries: list[Entry]
    actions: list[ThemeAction]
    shares: list[Share]
    demo: Demo


def load() -> dict:
    path = resources.files("depthmap") / "data" / "made_up_patients.json"
    return json.loads(path.read_text(encoding="utf-8"))


def make_person(name: str, role: str, now: datetime) -> tuple[Person, Session, DemoPerson]:
    person = Person(id=secrets.token_hex(16), role=role, made_up_name=name, created_at=now)
    token = secrets.token_urlsafe(32)
    session = Session(
        token_hash=token_hash(token),
        person_id=person.id,
        expires_at=now + timedelta(hours=DEMO_HOURS),
    )
    return person, session, DemoPerson(name=name, token=token)


def make_entry(
    item: dict,
    ids: dict[str, str],
    client_id: str,
    created_at: datetime,
    bank: QuestionBank,
    codebook_version: str,
) -> Entry:
    wish, other, own = item.get("episode", (None, None, None))
    analysis = Analysis(
        themes=item["themes"],
        candidate_themes=[],
        theme_confidence=[{"theme": theme, "confidence": "high"} for theme in item["themes"]],
        tone={"valence": 0, "arousal": 0, "labels": []},
        relational_episode=wish
        and {"wish": wish, "response_of_other": other, "response_of_self": own},
        change_talk=item.get("change_talk"),
        sustain_talk=item.get("sustain_talk"),
        reflection="Written by hand for the example, so there is no reflection.",
        follow_up_question="Not asked in the example?",
        client_emotion=item.get("feeling"),
        prompt_version="made-up",
        codebook_version=codebook_version,
    )
    return Entry(
        id=ids[item["key"]],
        client_id=client_id,
        question_id=item["question_id"],
        # an answer to a follow-up question has the question that was asked back
        question_text=item.get("question") or bank.get(item["question_id"]).text,
        follow_up_to=ids[item["follow_up_to"]] if "follow_up_to" in item else None,
        response=item["text"],
        created_at=created_at,
        analysis=analysis,
        prompt_version="made-up",
        codebook_version=codebook_version,
        provider="made-up",
    )


def build(now: datetime) -> MadeUp:
    """New copies of everyone in the file, with new ids and their answers dated back from now."""
    data, bank, version = load(), load_bank("v2"), load_codebook().version
    therapist, session, in_reply = make_person(data["therapist"], "therapist", now)
    made = MadeUp([therapist], [session], [], [], [], Demo(therapist=in_reply, patients=[]))
    for patient in data["patients"]:
        person, session, in_reply = make_person(patient["name"], "patient", now)
        made.people.append(person)
        made.sessions.append(session)
        made.demo.patients.append(in_reply)
        ids = {item["key"]: uuid4().hex for item in patient["entries"]}
        for place, item in enumerate(patient["entries"]):
            # a minute apart in the order of the file, so that a follow-up written on the same day
            # comes after the answer it follows
            written = now - timedelta(days=item["days_ago"], minutes=len(ids) - place)
            made.entries.append(make_entry(item, ids, person.id, written, bank, version))
        for effect, themes in patient["marks"].items():
            for theme, keys in themes.items():
                payload = {"entry_ids": [ids[key] for key in keys], "effect": effect}
                made.actions.append(
                    ThemeAction(
                        client_id=person.id,
                        theme_id=theme,
                        action="mark",
                        payload=payload,
                        created_at=now,
                    )
                )
        for source, target, label in patient["links"]:
            made.actions.append(
                ThemeAction(
                    client_id=person.id,
                    theme_id=source,
                    action="link",
                    payload={"into": target, "label": label},
                    created_at=now,
                )
            )
        # a patient with nothing shared has not invited anyone yet
        if patient["shared"]:
            # a minute apart, so the therapist's list has them in the order of the file
            since = now - timedelta(minutes=len(data["patients"]) - len(made.shares))
            made.shares.append(
                Share(
                    id=secrets.token_hex(16),
                    patient_id=person.id,
                    therapist_id=therapist.id,
                    themes=patient["shared"],
                    created_at=since,
                    accepted_at=since,
                    changed_at=since,
                )
            )
    return made
