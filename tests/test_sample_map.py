import json

import make_sample_map

from depthmap.codebook import load_codebook
from depthmap.safety import load_lexicon, screen


def test_the_example_on_the_page_is_what_compute_gives():
    # a stale file means scripts/make_sample_map.py was not run after a change
    assert json.loads(make_sample_map.TARGET.read_text(encoding="utf-8")) == json.loads(
        make_sample_map.build().model_dump_json()
    )


def test_the_page_has_the_name_of_every_theme():
    names = json.loads(make_sample_map.LABELS.read_text(encoding="utf-8"))
    assert names == {code.id: code.label for code in load_codebook().codes}
    assert json.loads(make_sample_map.NAMES.read_text(encoding="utf-8")) == make_sample_map.names()


def test_the_page_has_every_theme_under_one_area():
    areas = json.loads(make_sample_map.AREAS.read_text(encoding="utf-8"))
    assert areas == make_sample_map.areas()
    assert sorted(theme for area in areas for theme in area["themes"]) == sorted(
        code.id for code in load_codebook().codes
    )


def test_sample_answers_use_real_codes_and_pass_the_risk_check():
    codebook, lexicon = load_codebook(), load_lexicon()
    for item in json.loads(make_sample_map.SOURCE.read_text(encoding="utf-8"))["entries"]:
        assert all(codebook.get(theme) for theme in item["themes"]), item["id"]
        assert not screen(item["text"], lexicon).flagged, item["id"]


def test_quotes_in_the_sample_are_in_the_answer_they_come_from():
    for item in json.loads(make_sample_map.SOURCE.read_text(encoding="utf-8"))["entries"]:
        for quote in (item.get("change_talk"), item.get("sustain_talk")):
            assert not quote or quote.lower() in item["text"].lower(), item["id"]
