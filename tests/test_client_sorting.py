"""A client takes a theme off an answer, or picks one, and what the therapist sees of it."""

import pytest
from conftest import bearer
from test_sharing_api import (  # noqa: F401
    SECRET,
    SHARED,
    UNSHARED,
    UNSHARED_LABEL,
    accept,
    app,
    invite,
    make_app,
    put,
    read_page,
    refusal,
    release,
    share_with,
    shown,
    views,
    write,
)

from depthmap.map import ThemeAction
from depthmap.models import RelationalEpisode


def sort(app, entry_id, themes, name="pat"):  # noqa: F811
    return app.put(f"/entries/{entry_id}/themes", json={"themes": themes}, headers=bearer(name))


def rows(app, name="theo"):  # noqa: F811
    return app.get("/therapist/clients", headers=bearer(name)).json()


def answer_of(page, entry_id):
    return next(answer for answer in page["answers"] if answer["id"] == entry_id)


def test_a_theme_taken_off_is_out_of_every_part_of_the_page(app, repo):  # noqa: F811
    write(repo, "pat", "two", 20, ["holding-back", "went-well"], "two themes")
    marked = {"entry_ids": ["pat-two"], "effect": "hindered"}
    drawn = {"into": "went-well", "label": "my own words"}
    for action, payload in (("mark", marked), ("link", drawn)):
        repo.add_action(
            ThemeAction(client_id="id-pat", theme_id="holding-back", action=action, payload=payload)
        )
    share_id = share_with(app)
    release(app, share_id, "pat-w0", released=False)
    before = read_page(app, share_id).json()
    assert before["brief"]["recurring"][0]["count"] == 4
    assert before["brief"]["recurring"][0]["marks"]["hindered"] == 1
    assert before["map"]["links"]

    reply = sort(app, "pat-two", ["went-well"])
    assert reply.status_code == 200
    assert {choice["id"]: choice["answers"] for choice in reply.json()["choices"]} == {
        "holding-back": 6,
        UNSHARED: 4,
        "went-well": 2,
    }
    after = read_page(app, share_id).json()
    answer = answer_of(after, "pat-two")
    assert (answer["themes"], answer["marks"], answer["sorted_by_client"]) == (
        ["went-well"],
        {},
        False,
    )
    (theme,) = after["brief"]["recurring"]
    assert (theme["count"], theme["marks"]["hindered"]) == (3, 0)
    (drawn_theme,) = after["map"]["themes"]
    assert (drawn_theme["count"], "pat-two" in drawn_theme["entry_ids"]) == (3, False)
    assert drawn_theme["marks"] == {}
    # that one was taken off is not told, or the page would say that something is missing
    assert not any(other["sorted_by_client"] for other in after["answers"])
    # no other shared answer has the second theme, so its link goes with it
    sort(app, "pat-two", ["holding-back"])
    page = read_page(app, share_id)
    assert page.json()["map"]["links"] == []
    assert "went-well" not in page.text and "my own words" not in page.text


def test_what_the_model_worded_goes_with_the_themes_it_was_made_with(app, repo):  # noqa: F811
    write(repo, "pat", "told", 20, ["holding-back", "went-well"], "I said probably.")
    entry = repo.get("pat-told")
    episode = {
        "wish": "to refuse",
        "response_of_other": "asked twice",
        "response_of_self": "gave in",
    }
    analysis = entry.analysis.model_copy(
        update={
            "relational_episode": RelationalEpisode(**episode),
            "change_talk": "I want my Saturdays back",
            "sustain_talk": "the money is good",
        }
    )
    repo.delete_entry("id-pat", "pat-told")
    repo.add(entry.model_copy(update={"analysis": analysis}))
    share_id = share_with(app)
    release(app, share_id, "pat-told")
    worded = [*episode.values(), analysis.change_talk, analysis.sustain_talk]
    before = read_page(app, share_id)
    assert (before.json()["brief"]["moments"], before.json()["brief"]["change"]) == (1, 1)
    assert all(words in before.text for words in worded)

    sort(app, "pat-told", ["went-well"])
    after = read_page(app, share_id)
    assert (after.json()["brief"]["moments"], after.json()["brief"]["change"]) == (0, 0)
    assert "I said probably." in after.text
    assert [words for words in worded if words in after.text] == []
    # the client takes the change back, and the sentences are theirs to share again
    sort(app, "pat-told", None)
    assert read_page(app, share_id).json()["brief"] == before.json()["brief"]


def test_what_the_model_found_stays_beside_it_and_comes_back(app, repo):  # noqa: F811
    share_with(app)
    sort(app, "pat-s0", [])
    stored = repo.get("pat-s0")
    assert (stored.analysis.themes, stored.own_themes) == (["holding-back"], [])
    (entry,) = [
        each
        for each in app.get("/entries?limit=100", headers=bearer("pat")).json()
        if each["id"] == "pat-s0"
    ]
    assert (entry["analysis"]["themes"], entry["own_themes"]) == (["holding-back"], [])
    for undo in (None, ["holding-back"]):
        sort(app, "pat-s0", [])
        sort(app, "pat-s0", undo)
        assert repo.get("pat-s0").own_themes is None


def test_an_answer_in_sight_stays_there_while_its_themes_are_shared(app):  # noqa: F811
    share_id = share_with(app, themes=[*SHARED, UNSHARED])
    assert sort(app, "pat-m0", ["holding-back"]).status_code == 200
    assert "pat-m0" in shown(app, share_id)
    # without any theme it is out of sight, and a theme brings it back only with a new yes
    assert "pat-m0" not in sort(app, "pat-m0", []).json()["shares"][0]["shown"]
    assert "pat-m0" not in read_page(app, share_id).text
    (share,) = sort(app, "pat-m0", ["went-well"]).json()["shares"]
    assert "pat-m0" not in share["released"] and "pat-m0" not in share["shown"]
    assert "pat-m0" not in read_page(app, share_id).text
    assert "pat-m0" in release(app, share_id, "pat-m0").json()["shown"]


@pytest.mark.parametrize("themes", [["holding-back"], ["went-well"]])
def test_taking_a_theme_off_never_brings_an_answer_in_sight(app, repo, themes):  # noqa: F811
    # let in with all themes shared, and then one was taken back
    share_id = share_with(app, themes=[*SHARED, UNSHARED])
    write(repo, "pat", "after", 20, ["went-well"], f"about {SECRET}", to="pat-m0")
    release(app, share_id, "pat-after")
    put(app, share_id, {"themes": SHARED})
    before = rows(app)
    assert not {"pat-m0", "pat-after"} & set(shown(app, share_id))

    (share,) = sort(app, "pat-m0", themes).json()["shares"]
    # the answer itself, and the one to its follow-up question
    for entry_id in ("pat-m0", "pat-after"):
        assert entry_id not in share["released"] and entry_id not in share["shown"]
    page = read_page(app, share_id)
    for words in ("pat-m0", "pat-after", SECRET, UNSHARED, UNSHARED_LABEL):
        assert words not in page.text, words
    # and nothing tells the therapist that the client did something
    assert rows(app) == before
    # the two buttons stand there again
    assert "pat-m0" in release(app, share_id, "pat-m0").json()["shown"]
    picked = themes == ["went-well"]
    assert answer_of(read_page(app, share_id).json(), "pat-m0")["sorted_by_client"] is picked


def test_sorting_what_is_not_shared_leaves_the_therapists_side_as_it_was(app):  # noqa: F811
    share_id = share_with(app)
    before = (rows(app), read_page(app, share_id).json()["version"])
    for entry_id, themes in (("pat-u0", []), ("pat-m0", [UNSHARED]), ("pat-m1", ["self-kindness"])):
        assert sort(app, entry_id, themes).status_code == 200
        assert (rows(app), read_page(app, share_id).json()["version"]) == before, entry_id


def test_an_answer_without_a_theme_is_shared_once_its_writer_picked_one(app, repo):  # noqa: F811
    share_id = share_with(app)
    write(repo, "pat", "bare", 20, [], "The bus was late.")
    assert refusal(release(app, share_id, "pat-bare")) == (409, "not_shareable")
    assert sort(app, "pat-bare", ["friendships"]).status_code == 200
    # picked, and not shared yet: neither the theme nor the answer
    assert refusal(release(app, share_id, "pat-bare")) == (409, "theme_not_shared")
    put(app, share_id, {"themes": [*SHARED, "friendships"]})
    page = read_page(app, share_id)
    assert "friendships" not in page.text and "The bus" not in page.text
    release(app, share_id, "pat-bare")
    answer = answer_of(read_page(app, share_id).json(), "pat-bare")
    assert (answer["themes"], answer["sorted_by_client"]) == (["friendships"], True)


def test_a_shared_theme_that_is_on_no_answer_any_more_stays_in_the_choice(app):  # noqa: F811
    share_id = share_with(app)
    sort(app, "pat-w0", [])
    assert put(app, share_id, {"themes": ["went-well"]}).status_code == 200
    assert read_page(app, share_id).json()["themes"] == []


def test_only_the_writer_sorts_and_only_with_themes_of_the_list(app, repo):  # noqa: F811
    share_with(app)
    for name in ("paul", "theo"):
        assert sort(app, "pat-s0", [], name).status_code == 404
    too_many = ["holding-back", "went-well", UNSHARED, "friendships", "self-kindness"]
    for themes in (["no-such-theme"], ["went-well"] * 2, too_many):
        assert sort(app, "pat-s0", themes).status_code == 422, themes
    assert app.put("/entries/pat-s0/themes", json={"themes": []}).status_code == 401
    flagged = repo.get("pat-s0").model_copy(update={"id": "pat-flagged", "analysis": None})
    repo.add(flagged)
    assert refusal(sort(app, "pat-flagged", ["went-well"])) == (409, "not_shareable")
    assert repo.get("pat-s0").own_themes is None


def test_sorting_counts_on_the_clients_own_map_and_goes_with_the_answer(app, repo):  # noqa: F811
    sort(app, "pat-s0", ["friendships"])
    own = app.get("/map", headers=bearer("pat")).json()
    counts = {theme["id"]: theme["count"] for theme in own["themes"] + own["emerging"]}
    assert (counts["holding-back"], counts["friendships"]) == (5, 1)
    assert app.get("/me/export", headers=bearer("pat")).json()["entries"]
    app.delete("/entries/pat-s0", headers=bearer("pat"))
    assert "friendships" not in app.get("/me/sharing", headers=bearer("pat")).text


def test_a_second_therapist_keeps_the_answers_that_were_in_sight(app):  # noqa: F811
    first = share_with(app, themes=[*SHARED, UNSHARED])
    second = share_with(app, therapist="tara", themes=[*SHARED, UNSHARED])
    put(app, second, {"themes": SHARED})
    sort(app, "pat-m0", ["holding-back"])
    assert "pat-m0" in shown(app, first)
    assert "pat-m0" not in read_page(app, second, "tara").text
