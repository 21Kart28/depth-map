import pytest

from depthmap.codebook import load_codebook, parse_codebook


def make_code(**changes):
    code = {
        "id": "holding-back",
        "branch": "people",
        "label": "Holding something back",
        "definition": "Wanted to say something to a person and did not.",
        "example": "I wanted to tell her and said it was fine.",
        "counter_example": "Waiting for a better time to bring it up.",
    }
    return code | changes


def parse(*codes):
    branches = [{"id": "people", "label": "People", "covers": "Other people."}]
    return parse_codebook({"version": "test", "branches": branches, "codes": list(codes)})


def test_codebook_loads_29_codes():
    codebook = load_codebook()
    assert len(codebook.codes) == 29
    assert codebook.version == "v1.2-placeholder"


def test_get_returns_code():
    codebook = load_codebook()
    assert codebook.get("holding-back").branch == "people"
    assert codebook.get("no-such-code") is None


def test_duplicate_id_fails_with_the_id():
    with pytest.raises(ValueError, match="holding-back: duplicate id"):
        parse(make_code(), make_code())


def test_unknown_branch_fails_with_the_id():
    with pytest.raises(ValueError, match="holding-back: unknown branch"):
        parse(make_code(branch="diagnosis"))


def test_every_branch_has_a_code():
    codebook = load_codebook()
    assert {code.branch for code in codebook.codes} == {branch.id for branch in codebook.branches}


@pytest.mark.parametrize("field", ["definition", "example", "counter_example"])
def test_blank_text_fails_with_the_id(field):
    with pytest.raises(ValueError, match=f"holding-back: missing {field}"):
        parse(make_code(**{field: " "}))


def test_opposite_codes_are_read():
    codebook = load_codebook()
    assert codebook.get("holding-back").contradicted_by == ["naming-a-need"]
    assert codebook.get("putting-off-task").contradicted_by == []


@pytest.mark.parametrize("other", ["no-such-code", "a"], ids=["unknown code", "itself"])
def test_bad_opposite_code_fails_with_the_id(other):
    with pytest.raises(ValueError, match=f"code a: unknown contradicted_by '{other}'"):
        parse(make_code(id="a", contradicted_by=[other]))
