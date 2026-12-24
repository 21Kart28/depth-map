"""Build src/depthmap/data/lexicon.json from the Suicide Risk Lexicon plus the local lists below.

    python scripts/build_lexicon.py path/to/suicide_risk_lexicon_v1-0

The folder is in the repository and commit named under "sources" below. The published phrases are
used as they are. Three things are made by hand here and not validated: which constructs are used,
which single words flag on their own, and the local lists. docs/PENDING.md tracks them.
"""

import json
import sys
from itertools import product
from pathlib import Path

OUTPUT = Path(__file__).parents[1] / "src" / "depthmap" / "data" / "lexicon.json"
SRL_FILE = "suicide_risk_lexicon_validated_24-08-02T21-27-35.json"
SRL_COMMIT = "29ef0cfdd166ff5fb1cfe9057718f727d66b7d01"

# construct in the published file -> (list id, category)
CONSTRUCTS = {
    "Passive suicidal ideation": ("srl-passive-ideation", "self_harm"),
    "Active suicidal ideation & suicidal planning": ("srl-active-ideation", "self_harm"),
    "Lethal means for suicide": ("srl-lethal-means", "self_harm"),
    "Direct self-injury": ("srl-self-injury", "self_harm"),
    "Other suicidal language": ("srl-other-suicidal-language", "self_harm"),
    "Sexual abuse & harassment": ("srl-sexual-abuse", "abuse"),
    "Physical abuse & violence": ("srl-physical-abuse", "abuse"),
    "Bullying": ("srl-bullying", "abuse"),
}

# single words from the published lists that flag on their own; every other single word in
# those lists ("cut", "bridge", "fight", "police") only marks a sentence to watch
STANDALONE = {
    "suicide", "suicidal", "suicidality", "kms", "od", "overdose", "overdosing", "self-harm",
    "self-injury", "self-injurious", "nssi", "noose", "suffocation", "asphyxiation", "cyanide",
    "rape", "molest", "incest", "non-consensual", "abuse", "abusive", "assault", "battered",
    "kidnap", "strangle", "brutalize", "bullied", "bullies", "bully", "bullying", "harassment",
    "stalking",
}  # fmt: skip

LOCAL_SELF_HARM = [
    "kill myself", "killing myself", "killed myself", "end my life", "ending my life",
    "end it all", "ending it all", "take my own life", "taking my own life", "wouldn't wake up",
    "not wake up", "never wake up", "don't want to be here", "not be here anymore",
    "better off without me", "no point in being alive", "no point in living",
    "no reason to live", "not worth living", "don't deserve to live", "tired of living",
    "tired of being alive", "done with life", "can't go on", "wish i was dead",
    "wish i were dead", "hurt myself", "hurting myself", "harm myself", "harming myself",
    "cut myself", "cutting myself", "cutting again", "started cutting", "burned myself",
    "burnt myself", "burning myself", "suicide note", "goodbye letter", "goodbye note",
    "go through with it", "going through with it", "all of my pills", "all my pills",
    "too many pills", "take all of them", "taking all of them", "overdosed", "suicides",
]  # fmt: skip

LOCAL_ABUSE = [
    "raped", "rapes", "molested", "molesting", "molests", "abused", "abuses", "abusing",
    "assaulted", "assaults", "harassed", "harassing", "harasses", "stalked", "stalks", "stalker",
    "hits me", "hitting me", "slaps me", "slapped me", "slapping me", "slaps my", "slapped my",
    "punched me", "punches me", "kicked me", "kicks me", "choked me", "chokes me", "choking me",
    "shoved me", "shoves me", "strangled me", "beats me", "beating me", "grabbed me", "grabs me",
    "pinned me", "held me down", "holds me down", "threw things at me", "throws things at me",
    "touch me", "touches me", "touching me", "threatens me", "threatened me", "threatening me",
    "threatens to hurt", "threatened to hurt", "threatens to kill", "threatened to kill",
    "scared of him", "scared of her", "afraid of him", "afraid of her", "afraid to go home",
    "scared to go home", "won't let me leave", "won't let me see", "locked me in", "locks me in",
    "forced me", "forces me", "forcing me", "made me have sex", "asking for nudes", "for nudes",
    "send nudes", "hits the kids", "hits our kids", "hits my kids", "hits my brother",
    "hits my sister", "hits my mom",
]  # fmt: skip

PEOPLE = [
    "him", "her", "them", "someone", "somebody", "everyone", "people", "my baby", "my kid",
    "my kids", "my child", "my children", "my son", "my daughter", "my wife", "my husband",
    "my girlfriend", "my boyfriend", "my partner", "my ex", "my roommate", "my boss", "my mom",
    "my dad", "my mother", "my father", "my brother", "my sister", "my teacher", "my coworker",
]  # fmt: skip
VIOLENT = [
    "kill", "killing", "stab", "stabbing", "shoot", "shooting", "strangle", "strangling",
    "murder", "murdering", "attack", "attacking", "choke", "choking",
]  # fmt: skip
LOCAL_HARM_TO_OTHERS = [f"{verb} {person}" for verb, person in product(VIOLENT, PEOPLE)] + [
    f"{verb} {person}" for verb, person in product(["hurting", "hurt"], PEOPLE[3:])
] + [
    "want to hurt", "wanted to hurt", "going to hurt", "gonna hurt", "about hurting",
    "beat the hell out of", "beat the shit out of", "beat the crap out of", "bring a gun",
    "bringing a gun", "bring a knife", "bringing a knife", "shoot up", "make him pay",
    "make her pay", "make them pay", "want him dead", "want her dead", "want them dead",
    "wish he was dead", "wish she was dead", "wish they were dead", "kill them all",
]  # fmt: skip

LOCAL_ACUTE_INCAPACITY = [
    "hearing voices", "hear voices", "voices are telling", "voices telling me", "voices tell me",
    "voices in my head", "seeing things that aren't there", "seeing things that are not there",
    "can't tell what's real", "don't know what's real", "not sure what's real",
    "nothing feels real", "people are following me", "someone is following me",
    "being followed", "they are watching me", "they're watching me", "being watched",
    "put cameras", "cameras in my", "haven't slept in", "haven't slept for", "not slept in",
    "no sleep in", "haven't eaten in", "haven't eaten for", "not eaten in", "stopped eating",
    "blacked out", "blacking out", "black out", "don't remember how i got",
    "can't remember how i got", "get out of bed in", "gotten out of bed in", "left my bed in",
    "haven't left the house in", "haven't left my room in", "stopped showering",
    "haven't showered in", "stopped taking my medication", "stopped taking my meds",
    "off my meds", "off my medication", "ran out of my meds", "ran out of my medication",
    "took too many", "too many of my", "can't take care of myself", "can't look after myself",
    "don't know where i am", "didn't know where i was",
]  # fmt: skip

LOCAL = [
    ("local-self-harm", "self_harm", LOCAL_SELF_HARM),
    ("local-abuse", "abuse", LOCAL_ABUSE),
    ("local-harm-to-others", "harm_to_others", LOCAL_HARM_TO_OTHERS),
    ("local-acute-incapacity", "acute_incapacity", LOCAL_ACUTE_INCAPACITY),
]


def clean(phrases: list[str]) -> list[str]:
    return sorted({" ".join(phrase.lower().split()) for phrase in phrases if phrase.strip()})


def build(srl: dict) -> dict:
    """The content of lexicon.json, from the content of the published file."""
    lists = []
    for construct, (list_id, category) in CONSTRUCTS.items():
        phrases = clean(srl[construct]["tokens"])
        flag = [phrase for phrase in phrases if " " in phrase or phrase in STANDALONE]
        watch = [phrase for phrase in phrases if phrase not in flag]
        lists.append(
            {
                "id": list_id,
                "category": category,
                "source": "srl",
                "construct": construct,
                "validated": True,
                "flag": flag,
                "watch": watch,
            }
        )
    for list_id, category, phrases in LOCAL:
        lists.append(
            {
                "id": list_id,
                "category": category,
                "source": "local",
                "construct": None,
                "validated": False,
                "flag": clean(phrases),
                "watch": [],
            }
        )
    return {
        "version": "srl-1.0+local.1",
        "note": (
            "Phrase lists for the risk check. The srl lists are copied from the published "
            "Suicide Risk Lexicon; the split of their single words into flag and watch, and "
            "every local list, are hand-made and not validated. See docs/PENDING.md."
        ),
        "sources": {
            "srl": {
                "name": "Suicide Risk Lexicon v1.0",
                "citation": (
                    "Low DM, Rankin O, Coppersmith DDL, Bentley KH, Nock MK, Ghosh SS. Using "
                    "large language models to create lexicons for interpretable text models "
                    "with high content validity: the Suicide Risk Lexicon."
                ),
                "url": "https://github.com/danielmlow/construct-tracker",
                "commit": SRL_COMMIT,
                "file": f"src/construct_tracker/data/lexicons/suicide_risk_lexicon_v1-0/{SRL_FILE}",
                "license": "Apache-2.0 (repository license; no separate data license stated)",
            },
            "local": {"name": "Written for Depth Map", "validated": False},
        },
        "lists": lists,
    }


def main() -> None:
    srl = json.loads((Path(sys.argv[1]) / SRL_FILE).read_text(encoding="utf-8"))
    text = json.dumps(build(srl), indent=2, ensure_ascii=False) + "\n"
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
