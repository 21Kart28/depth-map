from datetime import UTC, datetime, timedelta

import pytest
from conftest import StubProvider, bearer
from fastapi.testclient import TestClient

from depthmap import made_up
from depthmap.api import create_app
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.map import compute
from depthmap.models import Usage
from depthmap.pipeline import Pipeline
from depthmap.questions import load_bank
from depthmap.sharing import shared_entries

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
DATA = made_up.load()
PATIENTS = {patient["name"]: patient for patient in DATA["patients"]}
CODEBOOK, BANK = load_codebook(), load_bank("v2")


def themes_of(patient):
    return {theme for item in patient["entries"] for theme in item["themes"]}


def recurring(patient):
    """The themes in three or more answers whose first and last are two weeks apart."""
    found = set()
    for theme in themes_of(patient):
        days = [item["days_ago"] for item in patient["entries"] if theme in item["themes"]]
        if len(days) >= 3 and max(days) - min(days) >= 14:
            found.add(theme)
    return found


def built(name):
    """One patient's entries, actions and shared themes from a fresh copy."""
    made = made_up.build(NOW)
    person = next(person for person in made.people if person.made_up_name == name)
    entries = [entry for entry in made.entries if entry.client_id == person.id]
    actions = [action for action in made.actions if action.client_id == person.id]
    return entries, actions, set(PATIENTS[name]["shared"])


# the file


def test_the_file_has_a_therapist_and_three_patients():
    assert DATA["therapist"]
    assert list(PATIENTS) == ["Maya", "Jonah", "Ines"]
    assert PATIENTS["Maya"]["shared"] and PATIENTS["Jonah"]["shared"]
    assert PATIENTS["Ines"]["shared"] == []


@pytest.mark.parametrize("patient", PATIENTS.values(), ids=PATIENTS)
def test_every_theme_and_question_is_a_real_one(patient):
    marked = {theme for themes in patient["marks"].values() for theme in themes}
    linked = {theme for source, target, _ in patient["links"] for theme in (source, target)}
    for theme in themes_of(patient) | set(patient["shared"]) | marked | linked:
        assert CODEBOOK.get(theme), theme
    assert set(patient["shared"]) | marked | linked <= themes_of(patient)
    for item in patient["entries"]:
        assert BANK.get(item["question_id"]), item["key"]
        assert len(set(item["themes"])) == len(item["themes"]) <= 4, item["key"]


@pytest.mark.parametrize("patient", PATIENTS.values(), ids=PATIENTS)
def test_no_text_is_flagged_by_the_phrase_lists(patient, settings, repo):
    pipeline = Pipeline(settings, StubProvider(), None, repo)
    for item in patient["entries"]:
        texts = [item["text"], item.get("question"), item.get("feeling"), *item.get("episode", [])]
        texts += [item.get("change_talk"), item.get("sustain_talk")]
        for text in filter(None, texts):
            assert not pipeline.phrase_lists_flag(text), item["key"]
    for _, _, label in patient["links"]:
        assert not pipeline.phrase_lists_flag(label), label


@pytest.mark.parametrize("patient", PATIENTS.values(), ids=PATIENTS)
def test_answers_are_twelve_to_sixteen_over_six_to_ten_weeks(patient):
    days = [item["days_ago"] for item in patient["entries"]]
    assert 12 <= len(days) <= 16
    assert 6 * 7 <= max(days) - min(days) <= 10 * 7
    keys = [item["key"] for item in patient["entries"]]
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize("patient", PATIENTS.values(), ids=PATIENTS)
def test_quotes_and_marks_and_follow_ups_point_at_their_answers(patient):
    seen = {}
    for item in patient["entries"]:
        for quote in (item.get("change_talk"), item.get("sustain_talk")):
            assert not quote or quote.lower() in item["text"].lower(), item["key"]
        # a follow-up comes after its answer in the file and has the question that was asked
        if "follow_up_to" in item:
            assert seen[item["follow_up_to"]]["days_ago"] >= item["days_ago"], item["key"]
            assert item["question"].endswith("?"), item["key"]
        seen[item["key"]] = item
    for themes in patient["marks"].values():
        for theme, keys in themes.items():
            for key in keys:
                assert theme in seen[key]["themes"], key


@pytest.mark.parametrize("patient", PATIENTS.values(), ids=PATIENTS)
def test_three_themes_keep_coming_back(patient):
    assert len(recurring(patient)) >= 3
    entries, actions, _ = built(patient["name"])
    on_the_map = {theme.id for theme in compute(entries, actions, CODEBOOK, BANK, now=NOW).themes}
    assert len(on_the_map) >= 3


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_a_theme_that_keeps_coming_back_is_left_unshared(name):
    patient = PATIENTS[name]
    assert recurring(patient) - set(patient["shared"])
    assert recurring(patient) & set(patient["shared"])


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_three_answers_have_a_shared_and_an_unshared_theme(name):
    patient = PATIENTS[name]
    shared = set(patient["shared"])
    both = [
        item["key"]
        for item in patient["entries"]
        if shared & set(item["themes"]) and set(item["themes"]) - shared
    ]
    assert len(both) >= 3


def test_maya_has_a_link_to_an_unshared_theme_and_one_between_shared_themes():
    shared = set(PATIENTS["Maya"]["shared"])
    links = PATIENTS["Maya"]["links"]
    shared_ends = {len({source, target} & shared) for source, target, _ in links}
    assert {1, 2} <= shared_ends


def test_jonah_has_a_shared_follow_up_to_an_unshared_answer():
    patient = PATIENTS["Jonah"]
    shared = set(patient["shared"])
    by_key = {item["key"]: item for item in patient["entries"]}
    chains = [
        item["key"]
        for item in patient["entries"]
        if "follow_up_to" in item
        and set(item["themes"]) <= shared
        and set(by_key[item["follow_up_to"]]["themes"]) - shared
    ]
    assert chains


def test_there_is_a_mark_on_a_shared_and_on_an_unshared_answer():
    on_shared = on_unshared = 0
    for name in ("Maya", "Jonah"):
        entries, actions, shared = built(name)
        shown = {entry.id for entry in shared_entries(entries, actions, shared)}
        for action in actions:
            for entry_id in action.payload.get("entry_ids", []):
                on_shared += entry_id in shown
                on_unshared += entry_id not in shown
    assert on_shared and on_unshared


# the copies


def test_every_copy_has_new_ids_and_tokens():
    first, second = made_up.build(NOW), made_up.build(NOW)
    for one, other in ((first.people, second.people), (first.entries, second.entries)):
        assert not {each.id for each in one} & {each.id for each in other}
    tokens = [person.token for demo in (first.demo, second.demo) for person in demo.patients]
    tokens += [first.demo.therapist.token, second.demo.therapist.token]
    assert len(set(tokens)) == 8
    assert [entry.response for entry in first.entries] == [
        entry.response for entry in second.entries
    ]


def test_a_copy_is_dated_back_from_now_and_nobody_in_it_can_sign_in():
    made = made_up.build(NOW)
    assert [(person.role, person.made_up_name) for person in made.people] == [
        ("therapist", DATA["therapist"]),
        ("patient", "Maya"),
        ("patient", "Jonah"),
        ("patient", "Ines"),
    ]
    assert all(person.username is None and not person.invited for person in made.people)
    assert {session.expires_at for session in made.sessions} == {NOW + timedelta(hours=24)}
    assert all(entry.created_at < NOW for entry in made.entries)
    assert {entry.provider for entry in made.entries} == {"made-up"}
    by_id = {entry.id: entry for entry in made.entries}
    follow_ups = [entry for entry in made.entries if entry.follow_up_to]
    assert follow_ups
    for entry in follow_ups:
        assert by_id[entry.follow_up_to].created_at < entry.created_at
        assert by_id[entry.follow_up_to].client_id == entry.client_id
    therapist = made.people[0]
    assert [(share.therapist_id, share.code_hash) for share in made.shares] == [
        (therapist.id, None)
    ] * 2


# POST /demo


@pytest.fixture
def visitor(repo):
    settings = Settings(_env_file=None, provider="fake")
    return TestClient(create_app(settings, StubProvider(), repo))


def start(visitor):
    reply = visitor.post("/demo")
    assert reply.status_code == 201, reply.json()
    return reply.json()


def patients_of(visitor, demo):
    return visitor.get("/therapist/patients", headers=bearer(demo["therapist"]["token"])).json()


def test_the_demo_starts_with_two_patients_who_share(visitor):
    demo = start(visitor)
    assert demo["therapist"]["name"] == DATA["therapist"]
    assert [person["name"] for person in demo["patients"]] == ["Maya", "Jonah", "Ines"]
    listed = patients_of(visitor, demo)
    assert [(patient["name"], patient["made_up"]) for patient in listed] == [
        ("Maya", True),
        ("Jonah", True),
    ]
    me = visitor.get("/me", headers=bearer(demo["therapist"]["token"])).json()
    assert (me["role"], me["made_up_name"], me["username"]) == (
        "therapist",
        DATA["therapist"],
        None,
    )
    # sharing between real accounts is off, and the made-up people are not in the counts
    assert visitor.get("/health").json()["sharing"] is False
    assert visitor.get("/usage").json() == {"sessions": 0, "answers": 0}


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_the_made_up_therapist_reads_nothing_the_patient_kept_back(visitor, name):
    demo = start(visitor)
    patient = PATIENTS[name]
    shared = set(patient["shared"])
    share_id = next(each["share_id"] for each in patients_of(visitor, demo) if each["name"] == name)
    path = f"/therapist/patients/{share_id}/map"
    reply = visitor.get(path, headers=bearer(demo["therapist"]["token"]))
    assert reply.status_code == 200
    body = reply.json()
    assert {theme["id"] for theme in body["themes"]} == shared
    assert len(body["map"]["themes"]) >= 2
    kept_back = [item for item in patient["entries"] if set(item["themes"]) - shared]
    for item in kept_back:
        assert item["text"][:60] not in reply.text, item["key"]
    for theme in themes_of(patient) - shared:
        assert theme not in reply.text
        assert CODEBOOK.get(theme).label not in reply.text
    for source, target, label in patient["links"]:
        assert ({source, target} <= shared) == (label in reply.text)
    for theme in body["map"]["themes"] + body["map"]["emerging"]:
        assert {other["id"] for other in theme["co_occurring"]} <= shared
    # a follow-up to an answer that was kept back can quote it
    kept_back_keys = {item["key"] for item in kept_back}
    for item in patient["entries"]:
        if item.get("follow_up_to") in kept_back_keys:
            assert item["text"][:60] not in reply.text, item["key"]
            assert item["question"] not in reply.text, item["key"]


def test_the_patient_who_shares_nothing_can_invite_the_therapist(visitor):
    demo = start(visitor)
    ines = bearer(demo["patients"][2]["token"])
    sharing = visitor.get("/me/sharing", headers=ines).json()
    assert (sharing["allowed"], sharing["shares"]) == (True, [])
    themes = [choice["id"] for choice in sharing["choices"][:2]]
    code = visitor.post("/me/shares", json={"themes": themes}, headers=ines).json()["code"]
    therapist = bearer(demo["therapist"]["token"])
    reply = visitor.post("/therapist/patients", json={"code": code}, headers=therapist)
    assert (reply.status_code, reply.json()["name"]) == (201, "Ines")
    assert len(patients_of(visitor, demo)) == 3


def test_two_visitors_get_two_sets_that_do_not_see_each_other(visitor):
    mine, theirs = start(visitor), start(visitor)
    share_id = patients_of(visitor, mine)[0]["share_id"]
    assert share_id not in {patient["share_id"] for patient in patients_of(visitor, theirs)}
    path = f"/therapist/patients/{share_id}/map"
    assert visitor.get(path, headers=bearer(mine["therapist"]["token"])).status_code == 200
    assert visitor.get(path, headers=bearer(theirs["therapist"]["token"])).status_code == 404
    maya = bearer(mine["patients"][0]["token"])
    assert visitor.delete(f"/me/shares/{share_id}", headers=maya).status_code == 204
    assert len(patients_of(visitor, mine)) == 1
    assert len(patients_of(visitor, theirs)) == 2


def test_a_made_up_person_reads_their_own_map_and_cannot_write(visitor):
    demo = start(visitor)
    maya = bearer(demo["patients"][0]["token"])
    assert len(visitor.get("/map", headers=maya).json()["themes"]) >= 3
    entry = {"question_id": "avoid-01", "response": "I put off the call again."}
    reply = visitor.post("/entries", json=entry, headers=maya)
    assert (reply.status_code, reply.json()["error"]) == (403, "made_up")


def test_a_made_up_token_stops_after_a_day(visitor, repo, monkeypatch):
    monkeypatch.setattr(made_up, "DEMO_HOURS", 0)
    demo = start(visitor)
    reply = visitor.get("/me", headers=bearer(demo["therapist"]["token"]))
    assert reply.status_code == 401


def test_old_made_up_people_are_deleted_with_everything_of_theirs(visitor, repo):
    old = made_up.build(datetime.now(UTC) - timedelta(hours=25))
    recent = made_up.build(datetime.now(UTC) - timedelta(hours=23))
    for made in (old, recent):
        repo.add_made_up(made.people, made.sessions, made.entries, made.actions, made.shares)
    therapist, maya = old.people[0], old.people[1]
    repo.view_share(old.shares[0].id, therapist.id, datetime.now(UTC))
    assert repo.list(maya.id) and repo.list_actions(maya.id) and repo.list_views(maya.id, None)

    start(visitor)
    for person in old.people:
        assert repo.list(person.id) == repo.list_actions(person.id) == []
        assert repo.list_shares(person.id) == repo.list_views(person.id, None) == []
        assert repo.find_person(old.sessions[0].token_hash, datetime.now(UTC)) is None
    assert repo.list_patients(therapist.id) == []
    assert len(repo.list_patients(recent.people[0].id)) == 2
    assert len(repo.list(recent.people[1].id, limit=None)) == len(PATIENTS["Maya"]["entries"])
    assert repo.usage() == Usage(sessions=0, answers=0)


def test_no_more_sets_than_the_cap(visitor, monkeypatch):
    monkeypatch.setattr(made_up, "MAX_DEMOS", 2)
    start(visitor)
    start(visitor)
    reply = visitor.post("/demo")
    assert (reply.status_code, reply.json()) == (
        503,
        {"error": "service_unavailable", "detail": "too busy, try again in a minute"},
    )


def test_starting_the_demo_is_limited_per_address(repo, monkeypatch):
    monkeypatch.setattr(made_up, "DEMO_TRIES", 2)
    # the limit on signing in is another one, and the example uses none of it
    monkeypatch.setattr("depthmap.accounts.TRIES", 1)
    settings = Settings(_env_file=None, provider="fake")
    limited = TestClient(create_app(settings, StubProvider(), repo))
    assert [limited.post("/demo").status_code for _ in range(3)] == [201, 201, 429]
    wrong = {"username": "nobody", "password": "wrong"}
    assert [limited.post("/sessions", json=wrong).status_code for _ in range(2)] == [401, 429]
