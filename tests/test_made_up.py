from datetime import UTC, datetime, timedelta

import pytest
from conftest import StubProvider, bearer
from fastapi.testclient import TestClient
from test_api import RISKY

from depthmap import made_up
from depthmap.api import create_app
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.map import compute
from depthmap.models import Usage
from depthmap.pipeline import Pipeline
from depthmap.questions import NOT_BETWEEN_SESSIONS, load_bank
from depthmap.sharing import shown_entries

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
DATA = made_up.load()
CLIENTS = {client["name"]: client for client in DATA["clients"]}
CODEBOOK, BANK = load_codebook(), load_bank("v2")


def themes_of(client):
    return {theme for item in client["entries"] for theme in item["themes"]}


def recurring(client):
    """The themes in three or more answers whose first and last are two weeks apart."""
    found = set()
    for theme in themes_of(client):
        days = [item["days_ago"] for item in client["entries"] if theme in item["themes"]]
        if len(days) >= 3 and max(days) - min(days) >= 14:
            found.add(theme)
    return found


def built(name):
    """One client's entries, actions and shared themes from a fresh copy."""
    made = made_up.build(NOW)
    person = next(person for person in made.people if person.made_up_name == name)
    entries = [entry for entry in made.entries if entry.client_id == person.id]
    actions = [action for action in made.actions if action.client_id == person.id]
    return entries, actions, next(each for each in made.shares if each.client_id == person.id)


# the file


def test_the_file_has_a_therapist_and_three_clients():
    assert DATA["therapist"]
    assert list(CLIENTS) == ["Maya", "Jonah", "Ines"]
    assert CLIENTS["Maya"]["shared"] and CLIENTS["Jonah"]["shared"]
    assert CLIENTS["Ines"]["shared"] == []


@pytest.mark.parametrize("client", CLIENTS.values(), ids=CLIENTS)
def test_every_theme_and_question_is_a_real_one(client):
    marked = {theme for themes in client["marks"].values() for theme in themes}
    linked = {theme for source, target, _ in client["links"] for theme in (source, target)}
    for theme in themes_of(client) | set(client["shared"]) | marked | linked:
        assert CODEBOOK.get(theme), theme
    assert set(client["shared"]) | marked | linked <= themes_of(client)
    assert DATA["emergency"]
    for item in client["entries"]:
        assert BANK.get(item["question_id"]), item["key"]
        # these are not asked between sessions
        assert item["question_id"] not in NOT_BETWEEN_SESSIONS, item["key"]
        assert len(set(item["themes"])) == len(item["themes"]) <= 4, item["key"]


@pytest.mark.parametrize("client", CLIENTS.values(), ids=CLIENTS)
def test_no_text_is_flagged_by_the_phrase_lists(client, settings, repo):
    pipeline = Pipeline(settings, StubProvider(), None, repo)
    for item in client["entries"]:
        texts = [item["text"], item.get("feeling"), *item.get("episode", [])]
        texts += [item.get("change_talk"), item.get("sustain_talk")]
        for text in filter(None, texts):
            assert not pipeline.phrase_lists_flag(text), item["key"]
    typed = [client[line]["text"] for line in ("agreed", "agenda") if line in client]
    for text in [*typed, *(label for _, _, label in client["links"])]:
        assert not pipeline.phrase_lists_flag(text), text


@pytest.mark.parametrize("client", CLIENTS.values(), ids=CLIENTS)
def test_answers_are_fourteen_to_twenty_four_over_six_to_ten_weeks(client):
    days = [item["days_ago"] for item in client["entries"]]
    assert 14 <= len(days) <= 24
    assert days == sorted(days, reverse=True)
    assert 6 * 7 <= max(days) - min(days) <= 10 * 7
    keys = [item["key"] for item in client["entries"]]
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize("client", CLIENTS.values(), ids=CLIENTS)
def test_quotes_and_marks_point_at_their_answers(client):
    seen = {item["key"]: item for item in client["entries"]}
    for item in client["entries"]:
        for quote in (item.get("change_talk"), item.get("sustain_talk")):
            assert not quote or quote.lower() in item["text"].lower(), item["key"]
    for themes in client["marks"].values():
        for theme, keys in themes.items():
            for key in keys:
                assert theme in seen[key]["themes"], key


@pytest.mark.parametrize("client", CLIENTS.values(), ids=CLIENTS)
def test_three_themes_keep_coming_back(client):
    assert len(recurring(client)) >= 3
    entries, actions, _ = built(client["name"])
    on_the_map = {theme.id for theme in compute(entries, actions, CODEBOOK, BANK, now=NOW).themes}
    assert len(on_the_map) >= 3


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_a_theme_that_keeps_coming_back_is_left_unshared(name):
    client = CLIENTS[name]
    assert recurring(client) - set(client["shared"])
    assert recurring(client) & set(client["shared"])


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_three_answers_have_a_shared_and_an_unshared_theme(name):
    client = CLIENTS[name]
    shared = set(client["shared"])
    both = [
        item["key"]
        for item in client["entries"]
        if shared & set(item["themes"]) and set(item["themes"]) - shared
    ]
    assert len(both) >= 3


def test_maya_has_a_link_to_an_unshared_theme_and_one_between_shared_themes():
    shared = set(CLIENTS["Maya"]["shared"])
    links = CLIENTS["Maya"]["links"]
    shared_ends = {len({source, target} & shared) for source, target, _ in links}
    assert {1, 2} <= shared_ends


def test_maya_keeps_one_answer_back_whose_themes_are_all_shared():
    client = CLIENTS["Maya"]
    (kept,) = [item for item in client["entries"] if item.get("kept")]
    assert set(kept["themes"]) <= set(client["shared"])
    _, _, share = built("Maya")
    assert not any(entry_id.endswith(kept["key"]) for entry_id in share.released)


def test_there_is_a_mark_on_a_shared_and_on_an_unshared_answer():
    on_shared = on_unshared = 0
    for name in ("Maya", "Jonah"):
        entries, actions, share = built(name)
        shown = {entry.id for entry in shown_entries(share, entries, actions)}
        assert shown == set(share.released)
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
    tokens = [person.token for demo in (first.demo, second.demo) for person in demo.clients]
    tokens += [first.demo.therapist.token, second.demo.therapist.token]
    assert len(set(tokens)) == 8
    assert [entry.response for entry in first.entries] == [
        entry.response for entry in second.entries
    ]


def test_a_copy_is_dated_back_from_now_and_nobody_in_it_can_sign_in():
    made = made_up.build(NOW)
    assert [(person.role, person.made_up_name) for person in made.people] == [
        ("therapist", DATA["therapist"]),
        ("client", "Maya"),
        ("client", "Jonah"),
        ("client", "Ines"),
    ]
    assert all(person.username is None and not person.invited for person in made.people)
    assert {session.expires_at for session in made.sessions} == {NOW + timedelta(hours=24)}
    assert all(entry.created_at < NOW for entry in made.entries)
    assert {entry.provider for entry in made.entries} == {"made-up"}
    therapist = made.people[0]
    assert [(share.therapist_id, share.client_id) for share in made.shares] == [
        (therapist.id, person.id) for person in made.people[1:]
    ]
    for share in made.shares:
        assert share.last_session_on < NOW.date() < share.next_session_on
        assert share.emergency == DATA["emergency"]
    assert [bool(share.released) for share in made.shares] == [True, True, False]


def test_all_ids_of_a_set_are_the_ids_of_the_pages_copy_behind_its_prefix():
    made, page = made_up.build(NOW), made_up.build(NOW, prefix="")
    prefix = made.demo.prefix
    assert (page.demo.prefix, len(prefix)) == ("", 33)
    for ours, theirs in (
        (made.people, page.people),
        (made.entries, page.entries),
        (made.shares, page.shares),
    ):
        assert [each.id for each in ours] == [prefix + each.id for each in theirs]
    assert {made_up.set_of(person) for person in made.people} == {prefix[:-1]}
    marked = [i for action in made.actions for i in action.payload.get("entry_ids", [])]
    assert marked and all(entry_id.startswith(prefix) for entry_id in marked)


# POST /demo


@pytest.fixture
def visitor(repo):
    settings = Settings(_env_file=None, provider="fake")
    return TestClient(create_app(settings, StubProvider(), repo))


def start(visitor):
    reply = visitor.post("/demo")
    assert reply.status_code == 201, reply.json()
    return reply.json()


def clients_of(visitor, demo):
    return visitor.get("/therapist/clients", headers=bearer(demo["therapist"]["token"])).json()


def page_of(visitor, demo, name):
    """What the made-up therapist gets when they open this client."""
    share_id = next(each["share_id"] for each in clients_of(visitor, demo) if each["name"] == name)
    path = f"/therapist/clients/{share_id}"
    return visitor.get(path, headers=bearer(demo["therapist"]["token"]))


def token_of(demo, name):
    return next(person["token"] for person in demo["clients"] if person["name"] == name)


def test_the_demo_starts_with_three_clients_of_whom_one_shares_nothing(visitor, repo):
    demo = start(visitor)
    assert demo["therapist"]["name"] == DATA["therapist"]
    assert [person["name"] for person in demo["clients"]] == ["Maya", "Jonah", "Ines"]
    listed = clients_of(visitor, demo)
    assert [
        (client["name"], client["made_up"], client["state"], client["answers"]) for client in listed
    ] == [
        ("Maya", True, "sharing", 19),
        ("Jonah", True, "sharing", 11),
        ("Ines", True, "nothing_shared", 0),
    ]
    me = visitor.get("/me", headers=bearer(demo["therapist"]["token"])).json()
    assert (me["role"], me["made_up_name"], me["username"]) == (
        "therapist",
        DATA["therapist"],
        None,
    )
    # sharing between real accounts is off, and the made-up people are not in the counts
    assert visitor.get("/health").json()["sharing"] is False
    assert repo.usage() == Usage(sessions=0, answers=0)


def rows(brief, part):
    return [(each["theme"], each["count"], each["asked"]) for each in brief[part]]


def test_what_maya_shows_before_the_next_session(visitor):
    page = page_of(visitor, start(visitor), "Maya").json()
    brief = page["brief"]
    assert (brief["total"], len(brief["new"])) == (19, 5)
    # she was asked about "Asking for something directly", so that one is not here
    assert brief["first_themes"] == ["getting-support", "reconsidering"]
    assert rows(brief, "recurring") == [
        ("went-well", 4, 2),
        ("holding-back", 3, 2),
        ("self-criticism-after-mistake", 3, 2),
        ("putting-off-task", 3, 3),
    ]
    assert rows(brief, "areas") == [("work-or-school", 9, 2)]
    assert page["agenda"] == CLIENTS["Maya"]["agenda"]["text"]
    assert page["agreed"] == CLIENTS["Maya"]["agreed"]["text"]


def test_what_jonah_shows_before_the_next_session(visitor):
    brief = page_of(visitor, start(visitor), "Jonah").json()["brief"]
    assert (brief["total"], brief["first_themes"]) == (11, ["self-kindness"])
    assert rows(brief, "areas")[0] == ("work-or-school", 6, 3)


def test_maya_starts_with_an_easy_question_and_goes_on_with_the_bank(visitor):
    demo = start(visitor)
    maya = bearer(token_of(demo, "Maya"))

    def asked(skip=""):
        return visitor.get(f"/questions/next{skip}", headers=maya).json()["id"]

    assert asked() == "func-02"
    assert asked("?skip=func-02") != "func-02"
    entry = {"question_id": "func-02", "response": NEW_ANSWER}
    assert visitor.post("/entries", json=entry, headers=maya).status_code == 201
    assert asked() != "func-02"


@pytest.mark.parametrize("name", ["Maya", "Jonah"])
def test_the_made_up_therapist_reads_nothing_the_client_kept_back(visitor, name):
    client = CLIENTS[name]
    shared = set(client["shared"])
    reply = page_of(visitor, start(visitor), name)
    assert reply.status_code == 200
    body = reply.json()
    released = [item for item in client["entries"] if made_up.is_released(item, client)]
    kept_back = [item for item in client["entries"] if item not in released]
    assert [answer["text"] for answer in body["answers"]] == [item["text"] for item in released]
    assert {theme["id"] for theme in body["themes"]} <= shared
    assert len(body["map"]["themes"]) >= 2
    assert len(kept_back) >= 4
    for item in kept_back:
        assert item["text"][:60] not in reply.text, item["key"]
    for theme in themes_of(client) - shared:
        assert theme not in reply.text
        assert CODEBOOK.get(theme).label not in reply.text
    for source, target, label in client["links"]:
        assert ({source, target} <= shared) == (label in reply.text)
    for theme in body["map"]["themes"] + body["map"]["emerging"]:
        assert {other["id"] for other in theme["co_occurring"]} <= shared


def test_the_client_who_shares_nothing_can_start(visitor):
    demo = start(visitor)
    ines = bearer(token_of(demo, "Ines"))
    page = page_of(visitor, demo, "Ines")
    assert (page.json()["answers"], page.json()["themes"]) == ([], [])
    for item in CLIENTS["Ines"]["entries"]:
        assert item["text"][:60] not in page.text
    sharing = visitor.get("/me/sharing", headers=ines).json()
    assert (sharing["allowed"], len(sharing["shares"])) == (True, 1)
    path = f"/me/shares/{sharing['shares'][0]['id']}"
    reply = visitor.put(path, json={"themes": ["naming-a-need"]}, headers=ines)
    assert reply.json()["shown"] == []
    body = {"entry_id": f"{demo['prefix']}i14", "released": True}
    assert visitor.put(f"{path}/answers", json=body, headers=ines).status_code == 200
    (answer,) = page_of(visitor, demo, "Ines").json()["answers"]
    assert answer["text"] == CLIENTS["Ines"]["entries"][-1]["text"]


def test_two_visitors_get_two_sets_that_do_not_see_each_other(visitor):
    mine, theirs = start(visitor), start(visitor)
    share_id = clients_of(visitor, mine)[0]["share_id"]
    assert share_id not in {client["share_id"] for client in clients_of(visitor, theirs)}
    path = f"/therapist/clients/{share_id}"
    assert visitor.get(path, headers=bearer(mine["therapist"]["token"])).status_code == 200
    assert visitor.get(path, headers=bearer(theirs["therapist"]["token"])).status_code == 404
    maya = bearer(mine["clients"][0]["token"])
    assert visitor.delete(f"/me/shares/{share_id}", headers=maya).status_code == 204
    states = ["sharing", "nothing_shared", "stopped"]
    assert [client["state"] for client in clients_of(visitor, mine)] == states
    states = ["sharing", "sharing", "nothing_shared"]
    assert [client["state"] for client in clients_of(visitor, theirs)] == states


NEW_ANSWER = "I put that task off again."


def write(visitor, token, text=NEW_ANSWER):
    entry = {"question_id": "avoid-01", "response": text}
    return visitor.post("/entries", json=entry, headers=bearer(token))


def test_a_visitor_answers_as_a_client_and_lets_the_therapist_see_it(visitor, repo):
    demo = start(visitor)
    maya = token_of(demo, "Maya")
    reply = write(visitor, maya)
    assert reply.status_code == 201
    entry = reply.json()
    assert entry["analysis"]["themes"] == ["putting-off-task"]
    assert NEW_ANSWER not in page_of(visitor, demo, "Maya").text
    share_id = f"{demo['prefix']}share-maya"
    body = {"entry_id": entry["id"], "released": True}
    path = f"/me/shares/{share_id}/answers"
    assert visitor.put(path, json=body, headers=bearer(maya)).status_code == 200
    page = page_of(visitor, demo, "Maya").json()
    assert (page["answers"][-1]["text"], page["brief"]["new"][0]) == (NEW_ANSWER, entry["id"])
    # still nobody real in the counts
    assert repo.usage() == Usage(sessions=0, answers=0)


def test_a_set_takes_five_answers_and_five_lines(visitor):
    demo, other = start(visitor), start(visitor)
    maya, jonah = token_of(demo, "Maya"), token_of(demo, "Jonah")
    tries = [write(visitor, each, f"I put it off, {n}") for n, each in enumerate([maya, jonah] * 3)]
    assert [reply.status_code for reply in tries] == [201] * 5 + [409]
    assert tries[-1].json()["error"] == "example_full"
    # whoever types this is a person, also in the example
    flagged = write(visitor, maya, RISKY)
    assert flagged.status_code == 201 and "paragraphs" in flagged.json()
    assert write(visitor, token_of(other, "Maya")).status_code == 201

    path = f"/me/shares/{demo['prefix']}share-maya/agenda"
    lines = [
        visitor.put(path, json={"text": f"The weekend, {n}"}, headers=bearer(maya))
        for n in range(6)
    ]
    assert [reply.status_code for reply in lines] == [200] * 5 + [409]
    assert lines[-1].json()["error"] == "example_full"
    assert page_of(visitor, demo, "Maya").json()["agenda"] == "The weekend, 4"


def test_the_example_has_half_of_the_limits():
    settings = Settings(
        _env_file=None,
        provider="anthropic",
        api_key="unused",
        daily_model_answers=3,
        monthly_budget=10,
        embedding_provider="local",
    )
    example = settings.for_the_example()
    assert (example.daily_model_answers, example.monthly_budget) == (1, 5)
    assert (example.provider, example.embedding_provider) == ("anthropic", "none")
    unlimited = Settings(_env_file=None, provider="fake").for_the_example()
    assert (unlimited.daily_model_answers, unlimited.monthly_budget) == (None, None)


def test_an_answer_in_the_example_counts_against_half_of_the_day(repo):
    settings = Settings(_env_file=None, provider="fake", daily_model_answers=2)
    visitor = TestClient(create_app(settings, StubProvider(), repo))
    maya = token_of(start(visitor), "Maya")
    assert write(visitor, maya).status_code == 201
    full = write(visitor, maya, "I put it off once more.")
    assert (full.status_code, full.json()["error"]) == (429, "daily_limit_reached")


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
    assert repo.list_clients(therapist.id) == []
    assert len(repo.list_clients(recent.people[0].id)) == 3
    assert len(repo.list(recent.people[1].id, limit=None)) == len(CLIENTS["Maya"]["entries"])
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
