"""The made-up people of the example: a therapist and a few clients, new copies for each visitor.

Their answers are in data/made_up_clients.json and were written by hand. No model reads them. A
visitor can add a few as one of the clients, and those are sorted like anyone else's.
"""

import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib import resources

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
# answers, and lines for the therapist, that one set takes. Each can cost a call to a model
DEMO_ANSWERS = 5
DEMO_LINES = 5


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
    path = resources.files("depthmap") / "data" / "made_up_clients.json"
    return json.loads(path.read_text(encoding="utf-8"))


def set_of(person: Person) -> str:
    """What the ids of everyone and everything made in the same set begin with."""
    return person.id.split("-")[0]


def make_person(
    prefix: str, name: str, role: str, now: datetime
) -> tuple[Person, Session, DemoPerson]:
    person_id = prefix + ("therapist" if role == "therapist" else name.lower())
    person = Person(id=person_id, role=role, made_up_name=name, created_at=now)
    token = secrets.token_urlsafe(32)
    session = Session(
        token_hash=token_hash(token),
        person_id=person.id,
        expires_at=now + timedelta(hours=DEMO_HOURS),
    )
    return person, session, DemoPerson(name=name, token=token)


def first_question(person: Person, answered: int) -> str | None:
    """The id of the question a made-up client starts with, as long as the visitor has added no
    answer. A tired visitor meets the easiest one first."""
    for client in load()["clients"]:
        if client["name"] == person.made_up_name and answered == len(client["entries"]):
            return client.get("first_question")
    return None


def make_entry(
    item: dict, prefix: str, client_id: str, written: datetime, bank: QuestionBank, version: str
) -> Entry:
    wish, other, own = item.get("episode", (None, None, None))
    analysis = Analysis(
        themes=item["themes"],
        candidate_themes=[],
        theme_confidence=[{"theme": theme, "confidence": "high"} for theme in item["themes"]],
        tone=None,
        relational_episode=wish
        and {"wish": wish, "response_of_other": other, "response_of_self": own},
        change_talk=item.get("change_talk"),
        sustain_talk=item.get("sustain_talk"),
        reflection=None,
        follow_up_question=None,
        client_emotion=item.get("feeling"),
        prompt_version="made-up",
        codebook_version=version,
    )
    return Entry(
        id=prefix + item["key"],
        client_id=client_id,
        question_id=item["question_id"],
        question_text=bank.get(item["question_id"]).text,
        response=item["text"],
        created_at=written,
        analysis=analysis,
        prompt_version="made-up",
        codebook_version=version,
        provider="made-up",
    )


def make_share(client: dict, data: dict, prefix: str, person: Person, now: datetime) -> Share:
    """A client's share with the therapist. What was typed has the dates in the file."""
    since = now - timedelta(days=max(item["days_ago"] for item in client["entries"]) + 1)
    agreed, agenda = client.get("agreed"), client.get("agenda")
    return Share(
        id=prefix + "share-" + client["name"].lower(),
        client_id=person.id,
        therapist_id=prefix + "therapist",
        themes=client["shared"],
        released=[prefix + item["key"] for item in client["entries"] if is_released(item, client)],
        emergency=data["emergency"],
        consent_version="made-up",
        created_at=since,
        last_session_on=now.date() - timedelta(days=client["last_session_days_ago"]),
        next_session_on=now.date() + timedelta(days=client["next_session_in_days"]),
        agreed=agreed and agreed["text"],
        agreed_at=agreed and now - timedelta(days=agreed["days_ago"]),
        agenda=agenda and agenda["text"],
        agenda_at=agenda and now - timedelta(days=agenda["days_ago"]),
    )


def is_released(item: dict, client: dict) -> bool:
    # kept: an answer whose themes are all shared, and the client still kept it to themselves
    return set(item["themes"]) <= set(client["shared"]) and not item.get("kept")


def make_actions(client: dict, prefix: str, person: Person, now: datetime) -> list[ThemeAction]:
    """What the client marked and linked on their themes."""

    def act(theme: str, action: str, payload: dict) -> ThemeAction:
        return ThemeAction(
            client_id=person.id, theme_id=theme, action=action, payload=payload, created_at=now
        )

    return [
        act(theme, "mark", {"entry_ids": [prefix + key for key in keys], "effect": effect})
        for effect, themes in client["marks"].items()
        for theme, keys in themes.items()
    ] + [
        act(source, "link", {"into": target, "label": label})
        for source, target, label in client["links"]
    ]


def build(now: datetime, prefix: str | None = None) -> MadeUp:
    """New copies of everyone in the file, with new ids and their answers dated back from now.

    The page has a copy of its own, made with an empty prefix, which it shows until the server has
    answered. So the ids of a set are those ids behind one random prefix.
    """
    prefix = f"{secrets.token_hex(16)}-" if prefix is None else prefix
    data, bank, version = load(), load_bank("v2"), load_codebook().version
    therapist, session, in_reply = make_person(prefix, data["therapist"], "therapist", now)
    demo = Demo(prefix=prefix, therapist=in_reply, clients=[])
    made = MadeUp([therapist], [session], [], [], [], demo)
    for client in data["clients"]:
        person, session, in_reply = make_person(prefix, client["name"], "client", now)
        made.people.append(person)
        made.sessions.append(session)
        demo.clients.append(in_reply)
        for place, item in enumerate(client["entries"]):
            # a minute apart in the order of the file, for two that were written on the same day
            minutes = len(client["entries"]) - place
            written = now - timedelta(days=item["days_ago"], minutes=minutes)
            made.entries.append(make_entry(item, prefix, person.id, written, bank, version))
        made.actions += make_actions(client, prefix, person, now)
        made.shares.append(make_share(client, data, prefix, person, now))
    return made
