"""The risk check, analysis, retrieval and Map used one after another, the way the API will."""

from datetime import UTC, datetime, timedelta

from conftest import StubProvider

from depthmap.analysis import analyze
from depthmap.codebook import load_codebook
from depthmap.map import compute
from depthmap.models import Entry
from depthmap.providers import FakeEmbeddingProvider, FakeProvider
from depthmap.questions import check_targets, load_bank
from depthmap.retrieval import best, vector_scores
from depthmap.safety import build_safe_response, load_lexicon, screen
from depthmap.validator import load_rules

CODEBOOK = load_codebook()
BANK = load_bank("v2")
LEXICON = load_lexicon()
RULES = load_rules()
START = datetime(2026, 11, 1, tzinfo=UTC)

ANSWERS = [
    (0, "avoid-01", "I kept putting off the task of calling my landlord about the lease."),
    (8, "func-02", "Work was fine. I am still putting off that landlord task."),
    (16, "rel-ep-01", "My roommate asked about the lease and I said I was putting that task off."),
]


def write_entry(repo, provider, embedder, day, question_id, answer):
    question = BANK.get(question_id)
    risk = screen(answer, LEXICON, provider)
    assert not risk.flagged
    analysis = analyze(question.text, answer, provider, CODEBOOK, RULES)
    entry = Entry(
        question_id=question.id,
        question_text=question.text,
        response=answer,
        created_at=START + timedelta(days=day),
        analysis=analysis,
        prompt_version=analysis.prompt_version,
        codebook_version=analysis.codebook_version,
        provider=provider.name,
    )
    return repo.add(entry, embedder.embed([answer])[0], embedder.name)


def test_flagged_entry_gets_the_fixed_reply_and_reaches_no_model():
    provider = StubProvider()
    risk = screen("Honestly I've been thinking about killing myself again.", LEXICON, provider)
    assert risk.flagged
    assert risk.categories == ["self_harm"]
    assert provider.calls == 0
    reply = build_safe_response(emergency_instructions="Call the clinic's on-call line.")
    assert reply.generated_by_model is False
    assert reply.resources[0].contact.startswith("call or text 988")


def test_clear_entries_can_be_retrieved_and_mapped(repo):
    provider, embedder = FakeProvider(), FakeEmbeddingProvider()
    check_targets(BANK.questions, CODEBOOK.active_ids())
    entries = [write_entry(repo, provider, embedder, *answer) for answer in ANSWERS]

    newest = entries[-1]
    query = embedder.embed([newest.response])[0]
    earlier = repo.list_with_embeddings("local", embedder.name)[1:]
    scores = vector_scores(query, [vector for _, vector in earlier])
    found = best([entry for entry, _ in earlier], scores, k=2, threshold=0.3)
    assert {scored.entry.id for scored in found} == {entries[0].id, entries[1].id}
    assert all(0 < scored.score <= 1 for scored in found)

    result = compute(repo.list("local", limit=None), [], CODEBOOK, BANK)
    theme = next(theme for theme in result.themes if theme.id == "putting-off-task")
    assert theme.entry_ids == [entry.id for entry in entries]
    # only the first question asks about putting something off
    assert (theme.prompted_count, theme.unprompted_count) == (1, 2)
