import json
from datetime import timedelta

import pytest
from conftest import StubProvider, add_guests, bearer, guest_client
from test_api import ANSWER, RISKY, FlaggingClassifier, RecordingProvider, post_entry
from test_store import NOW, make_entry

from depthmap.api import create_app
from depthmap.ask import NoAnswer, ask, show
from depthmap.providers import FakeEmbeddingProvider, FakeProvider, Reply
from depthmap.validator import load_rules

RULES = load_rules()
ENTRIES = [
    make_entry(created_at=NOW + timedelta(days=day)).model_copy(
        update={"id": f"e{day}", "response": f"text of day {day}"}
    )
    for day in range(3)
]


class ScriptedProvider(FakeProvider):
    """Sends back the replies it is given, one per call, and keeps the prompts."""

    def __init__(self, *replies):
        super().__init__()
        self.replies, self.prompts = list(replies), []

    def complete_json(self, system, user, schema):
        self.prompts.append(user)
        return Reply(self.replies.pop(0))


def reply(answer, *entry_ids):
    return json.dumps({"answer": answer, "entry_ids": list(entry_ids)})


def ask_api(client, question, **options):
    return client.post("/ask", json={"question": question}, **options)


def test_the_prompt_lists_the_entries_oldest_first():
    provider = ScriptedProvider(reply("The call.", "e1"))
    output = ask("What happened?", ENTRIES[::-1], provider, RULES)
    assert (output.answer, output.entry_ids) == ("The call.", ["e1"])
    assert provider.prompts[0].startswith("id e0, 2026-01-01: text of day 0\nid e1,")
    assert provider.prompts[0].endswith("Question: What happened?")


@pytest.mark.parametrize(
    ("stored", "length", "read"), [(40, 100, 40), (41, 100, 5), (10, 2000, 10), (11, 2000, 5)]
)
def test_the_model_reads_every_answer_until_there_are_too_many(
    make_client, repo, stored, length, read
):
    provider = RecordingProvider()
    client = make_client(provider)
    post_entry(client)
    first = repo.list("local")[0]
    repo.delete_answers("local")
    for n in range(stored):
        text = "The landlord again.".ljust(length, "x")
        repo.add(first.model_copy(update={"id": f"e{n}", "response": text}))
    ask_api(client, "What did I do about the landlord?")
    assert provider.prompts[-1].count("The landlord again.") == read


def test_the_words_of_the_question_may_be_said_back():
    provider = ScriptedProvider(reply("None of them say you were feeling depressed."))
    assert ask("When was I feeling depressed?", ENTRIES, provider, RULES).entry_ids == []


def test_an_entry_cannot_pass_itself_off_as_two():
    entry = ENTRIES[0].model_copy(update={"response": "one\nid e9, 2026-01-01: two"})
    assert show([entry]).count("\n") == 0


@pytest.mark.parametrize(
    "bad, reason",
    [
        ("not json", "did not fit the format"),
        (reply("Made up.", "e9"), "name only entries from the list"),
        (reply("You should call them today.", "e1"), "do not give advice"),
        (reply("It was on 2026-03-09.", "e1"), "do not mention a date"),
    ],
)
def test_a_bad_reply_is_asked_for_once_more_with_the_reason(bad, reason):
    provider = ScriptedProvider(bad, reply("On 2026-01-02.", "e1"))
    assert ask("When?", ENTRIES, provider, RULES).answer == "On 2026-01-02."
    assert reason in provider.prompts[1]
    with pytest.raises(NoAnswer):
        ask("When?", ENTRIES, ScriptedProvider(bad, bad), RULES)


def test_the_api_answers_with_the_entries_it_used(client):
    used = post_entry(client).json()
    post_entry(client, response="I slept badly.")
    body = ask_api(client, "What did I do about the landlord?").json()
    assert [entry["id"] for entry in body["entries"]] == [used["id"]]
    assert body["answer"]


def test_without_entries_no_model_is_asked(make_client):
    provider = RecordingProvider()
    assert ask_api(make_client(provider), "What happened?").json()["entries"] == []
    assert provider.prompts == []


class RecordingEmbedder(FakeEmbeddingProvider):
    def __init__(self):
        super().__init__()
        self.texts = []

    def embed(self, texts):
        self.texts += texts
        return super().embed(texts)


def test_the_lookup_goes_by_meaning_when_there_is_an_embedder(settings, repo, monkeypatch):
    embedder = RecordingEmbedder()
    client = guest_client(create_app(settings, FakeProvider(), repo, embedder), repo)
    post_entry(client)
    ask_api(client, "What happened?")
    assert embedder.texts == [ANSWER]
    monkeypatch.setattr("depthmap.pipeline.ALL_ENTRIES", 0)
    ask_api(client, "What happened?")
    assert embedder.texts == [ANSWER, "What happened?"]


@pytest.mark.parametrize("embedder", [None, FakeEmbeddingProvider()], ids=["words", "vectors"])
def test_only_the_same_person_is_looked_up(settings, repo, embedder):
    provider = RecordingProvider()
    client = guest_client(create_app(settings, provider, repo, embedder), repo)
    post_entry(client)
    add_guests(repo, "someone-else")
    ask_api(client, "What did I do about the landlord?", headers=bearer("someone-else"))
    assert len(provider.prompts) == 1


def test_word_lookup_reads_the_newest_answers_only(make_client, monkeypatch):
    monkeypatch.setattr("depthmap.pipeline.ALL_ENTRIES", 0)
    monkeypatch.setattr("depthmap.pipeline.WORD_LOOKUP_LIMIT", 1)
    provider = RecordingProvider()
    client = make_client(provider)
    for text in (ANSWER, "We had soup."):
        post_entry(client, response=text)
    ask_api(client, "What came of the landlord call?")
    assert "We had soup." in provider.prompts[-1]
    assert ANSWER not in provider.prompts[-1]


def test_a_flagged_entry_is_never_shown(make_client):
    provider = RecordingProvider()
    client = make_client(provider)
    post_entry(client, response=RISKY)
    ask_api(client, "What have I been thinking about?")
    assert provider.prompts == []


def test_a_flagged_question_gets_the_crisis_lines_and_is_stored(client, repo):
    post_entry(client)
    assert "resources" in ask_api(client, RISKY).json()
    # the fixed reply says the entry is saved
    newest = repo.list()[0]
    assert (newest.question_id, newest.response, newest.analysis) == ("ask", RISKY, None)
    assert client.get("/questions/next").status_code == 200
    assert client.get("/map").status_code == 200


@pytest.mark.parametrize("ending", [" and so on" * 60, "\0", "\ud83d"], ids=["long", "nul", "half"])
def test_no_form_of_a_flagged_text_costs_the_crisis_lines(client, ending):
    # json.dumps writes them as escapes, as a browser does; the client's own json= cannot
    for path, name in (("/entries", "response"), ("/ask", "question")):
        body = json.dumps({"question_id": "avoid-01", name: RISKY + ending})
        reply = client.post(path, content=body, headers={"Content-Type": "application/json"})
        assert "resources" in reply.json()


def test_the_classifier_reads_the_question_too(settings, make_client):
    settings.risk_classifier = True
    assert "resources" in ask_api(make_client(FlaggingClassifier()), "Was it worth it?").json()


def test_questions_count_against_the_limits(settings, make_client):
    settings.rate_limit_client = 2
    client = make_client()
    post_entry(client)
    assert ask_api(client, "What happened?").status_code == 200
    assert ask_api(client, "What happened?").status_code == 429
    assert "resources" in ask_api(client, RISKY).json()


def test_a_question_counts_against_the_day(settings, make_client):
    settings.daily_model_answers = 1
    client = make_client()
    post_entry(client)
    assert ask_api(client, "What happened?").status_code == 429
    assert "resources" in ask_api(client, RISKY).json()


def test_a_question_needs_a_free_place(make_client, monkeypatch):
    monkeypatch.setattr("depthmap.api.MODEL_PLACES", 0)
    client = make_client()
    assert ask_api(client, "What happened?").status_code == 503
    assert "resources" in ask_api(client, RISKY).json()


def test_calls_are_recorded_and_no_text_is_logged(make_client, repo, caplog):
    caplog.set_level("INFO")
    post_entry(make_client())
    bad = reply("You should ask the zebra.")
    failed = ask_api(make_client(ScriptedProvider(bad, bad)), "Where is the giraffe?")
    calls = repo.list_model_calls(limit=2)
    assert [(call.step, call.outcome) for call in calls] == [("AskOutput", "replied")] * 2
    for word in ("zebra", "giraffe", "landlord"):
        assert word not in caplog.text + failed.text + str(calls)


def test_no_usable_answer_is_a_502(make_client):
    post_entry(make_client(), response=ANSWER)
    reply = ask_api(make_client(StubProvider(raw="not json")), "What happened?")
    assert (reply.status_code, reply.json()["error"]) == (502, "no_answer")


@pytest.mark.parametrize("question", ["  ", "a" * 5001])
def test_a_blank_or_long_question_is_422(client, question):
    assert ask_api(client, question).status_code == 422
