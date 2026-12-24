from build_lexicon import OUTPUT, build, json


def test_script_gives_the_lexicon_file():
    # the published file is not in the repo, so its phrases are taken back out of lexicon.json.
    # an edit made in lexicon.json and not in the script fails here
    stored = OUTPUT.read_text(encoding="utf-8")
    published = {
        phrases["construct"]: {"tokens": phrases["flag"] + phrases["watch"]}
        for phrases in json.loads(stored)["lists"]
        if phrases["source"] == "srl"
    }
    assert json.dumps(build(published), indent=2, ensure_ascii=False) + "\n" == stored
