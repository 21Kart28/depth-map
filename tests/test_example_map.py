import json

from example_map import ANSWERS, OUTPUT, example_map


def test_the_file_on_the_web_page_is_what_the_map_rule_gives():
    # if this fails, run python scripts/example_map.py
    assert json.loads(OUTPUT.read_text(encoding="utf-8")) == example_map()


def test_a_theme_that_came_up_twice_is_left_out():
    assert sum("friendships" in themes for _, themes, _ in ANSWERS) == 2
    assert "friendships" not in [theme["id"] for theme in example_map()["themes"]]
