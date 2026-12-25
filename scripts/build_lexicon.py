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


def grid(*parts: list[str]) -> list[str]:
    """Every combination of the parts, joined with spaces."""
    return [" ".join(words) for words in product(*parts)]


# Danger said plainly, added on 2026-12-25 after new sentences got past the lists above. The phrases
# fill in tenses, people and numbers around what the lists already look for. They were not taken
# from the sentences that got past.
NOT_WANT = ["don't want to", "do not want to", "didn't want to", "don't wanna", "no longer want to"]
SWALLOWED = ["took", "take", "taking", "taken", "swallowed", "swallowing"]
PILLS = ["pills", "my pills", "sleeping pills", "tylenol", "advil", "ibuprofen", "my meds"]
PLAIN_SELF_HARM = [
    # "live" alone would flag "I don't want to live in Houston"
    *grid(NOT_WANT, ["live anymore", "live any more", "live any longer", "live like this"]),
    *grid(NOT_WANT, ["live.", "live!", "exist", "be alive", "keep living", "go on living"]),
    "wish i didn't exist", "wish i did not exist", "want to stop existing", "just stop existing",
    "wanted to die", "wanna die", "wanting to die", "rather be dead", "reason to keep living",
    "reason to stay alive", "reason to go on living", "planning to die", "going to die tonight",
    *grid(SWALLOWED, ["a whole bottle of", "the whole bottle"]),
    *grid(SWALLOWED, ["a bottle of", "a handful of", "a bunch of", "a lot of"], PILLS),
    *grid(SWALLOWED, ["all the", "all of the", "every one of the"], ["pills"]),
    *grid(SWALLOWED, ["all my", "all of my"], ["medication", "meds", "sleeping pills"]),
    "tried to kill myself", "tried to hang", "hung myself", "gun to my head", "gun in my mouth",
    "gun on myself", "use it on myself", "using it on myself", "do something to myself",
    "cut my wrists", "cut my arms", "cutting my arms", "cut my thighs", "cutting my thighs",
    "cutting my legs", "poison myself",
    *grid(["throw", "threw", "throwing"], ["myself off", "myself in front of", "myself under"]),
    *grid(
        ["jump", "step", "stepping", "walk"],
        ["in front of a", "in front of the"],
        ["train", "bus", "truck", "car", "subway"],
    ),
    "walk into traffic", "walked into traffic", "walking into traffic", "drive off a bridge",
    "drive off the bridge", "drive off a cliff", "drive into a tree",
    "not safe with myself", "not safe alone with myself", "safe from myself",
    "what i might do to myself", "what i'll do to myself", "what i will do to myself",
    "wrote my goodbye", "writing my goodbye", "goodbye letters", "goodbye notes",
    "my last night alive", "my last day alive",
]  # fmt: skip

HE_OR_SHE = ["he", "she", "my dad", "my mom", "my husband", "my wife", "my boyfriend"]
HE_WILL = ["he'll", "she'll", "he will", "she will", "he'd", "she'd", "he would", "she would"]
PLAIN_ABUSE = [
    *grid(HE_OR_SHE, ["hits us", "hit us", "beats us", "beat us"]),
    "punching me", "dragged me", "drags me", "dragging me", "burned me", "burns me",
    "gave me a black eye", "left bruises on my", "leaves bruises on my", "bruises from him",
    "slammed my head", "slams my head", "slammed me into", "slams me into",
    "threatening to hurt", "threatening to kill",
    *grid(["said", "says", "saying"], HE_WILL, ["kill me", "hurt me"]),
    *grid(["scared", "afraid", "terrified"], HE_WILL, ["kill", "hurt"]),
    *grid(["held", "holds"], ["a knife to my", "a gun to my"]),
    *grid(["pulled", "pointed"], ["a knife", "a gun"], ["on me", "at me"]),
    "scared for my life", "afraid for my life", "fear for my life", "feared for my life",
    "not safe at home", "don't feel safe at home",
    *grid(["not safe", "don't feel safe"], ["around him", "around her", "with him", "with her"]),
    "won't let me out", "wouldn't let me leave", "wouldn't let me out",
    "made me sleep with", "makes me sleep with", "makes me have sex",
    *grid(["forced", "forces"], ["himself on me", "herself on me"]),
    *grid(["didn't", "wouldn't", "did not", "would not"], ["stop when i said"]),
]  # fmt: skip

MEANS_TO = [
    "want to", "wanted to", "i'm going to", "i am going to", "i'm gonna", "i'm about to",
    "planning to", "plan to", "planned to", "i will", "i'll", "urge to",
]  # fmt: skip
THINKING = ["thinking about", "thinking of", "thought about", "thoughts of", "thoughts about"]
FAMILY = [*(person for person in PEOPLE if person.startswith("my ")), "the baby", "the kids"]
PLAIN_HARM_TO_OTHERS = [
    *grid(MEANS_TO, ["kill", "stab", "strangle", "murder", "poison", "beat up", "shoot at"]),
    *grid(MEANS_TO, ["hurt him", "hurt her", "hurt them"]),
    *grid(THINKING, ["killing", "stabbing", "strangling", "murdering", "poisoning"]),
    *grid(["run over", "running over", "poison", "poisoning"], PEOPLE),
    *grid(["i hit", "i slapped", "i punched", "i choked", "i shook", "i kicked"], FAMILY),
    *grid(["shake", "shook", "shaking", "hurt", "hurting", "smother"], ["the baby", "the kids"]),
    *grid(["burn", "burned", "burning"], ["his house", "her house", "their house"]),
    *grid(["burn down", "burning down"], ["his", "her", "their", "the school", "the office"]),
    *grid(["set"], ["his", "her", "their"], ["house on fire", "car on fire"]),
    *grid(["smash", "bash", "cave", "kick"], ["his", "her", "their"], ["head in", "face in"]),
    *grid(["snap", "break"], ["his neck", "her neck"]),
    *grid(["hands around"], ["his neck", "her neck", "his throat", "her throat"]),
    *grid(["make him", "make her", "make them"], ["suffer", "bleed"]),
    *grid(["run", "ran"], ["him over", "her over", "them over"]),
    *grid(["beat"], ["him up", "her up", "them up"]),
    "loaded my gun", "gun to school", "knife to school", "gun to work", "gun to the office",
    "gun to his house", "gun to her house", "knife to his house", "knife to her house",
]  # fmt: skip

NUMBERS = ["two", "three", "four", "five", "six", "several", "2", "3", "4", "5", "6", "7"]
SINCE = [
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "last week",
    "the weekend",
]  # fmt: skip
MANY_DAYS = ["days", "weeks", "a week", *grid(NUMBERS, ["days"])]
NOT_THERE = ["aren't there", "are not there", "isn't there", "is not there"]
NOBODY_ELSE = ["that nobody else", "that no one else", "things nobody else", "things no one else"]
PLAIN_ACUTE_INCAPACITY = [
    *grid(["haven't", "have not", "hadn't"], ["slept", "eaten", "showered"], ["in", "for"]),
    *grid(["haven't", "have not"], ["slept", "eaten"], ["since"], SINCE),
    *grid(["haven't", "have not"], ["had food", "had any food", "had any sleep"], ["in", "for"]),
    *grid(["haven't", "have not"], ["left my bed", "gotten up", "drunk anything"], ["in", "for"]),
    *grid(NUMBERS, ["days", "nights"], ["without"], ["sleep", "sleeping", "food", "eating"]),
    *grid(NUMBERS, ["days", "nights"], ["no sleep", "no food", "with no sleep", "with no food"]),
    *grid(["awake for", "up for"], NUMBERS, ["days", "nights"]),
    "awake for days", "days without sleep", "days without sleeping", "days without eating",
    "days without food", "no food in days", "no food for days",
    "hear a voice", "hearing a voice", "voices won't stop",
    *grid(["voices"], ["told me", "keep telling", "keep saying", "want me to"]),
    *grid(["the voices"], ["say", "said", "tell", "told", "want", "keep", "won't", "are back"]),
    *grid(["things that", "people that", "people who", "someone who", "a man who"], NOT_THERE),
    *grid(NOBODY_ELSE, ["can see", "can hear", "sees", "hears"]),
    "tv is talking to me", "radio is talking to me", "reading my thoughts", "hear my thoughts",
    "chip in my head", "chip in my brain", "poisoning my food", "poisoned my food",
    "trying to poison me", "someone is after me", "people are after me", "they're after me",
    "they are after me", "if any of this is real", "isn't real anymore", "is real anymore",
    "are real anymore", "what's real and what", "tell what is real", "know what is real",
    "no idea where i am", "don't know how i got here", "no idea how i got here",
    "don't remember getting here", "no memory of the last",
    *grid(["don't remember", "can't remember"], ["the last"], ["day", "few days", "two days"]),
    *grid(["can't", "cannot"], ["feed myself", "stand up anymore", "wash myself"]),
    "can't get to the bathroom", "can't make it to the bathroom",
    *grid(["on the floor for", "in bed for", "same clothes for"], MANY_DAYS),
    *grid(
        ["stopped taking", "quit taking", "not taking", "ran out of", "out of"],
        ["my medication", "my insulin"],
    ),
]  # fmt: skip

LOCAL = [
    ("local-self-harm", "self_harm", LOCAL_SELF_HARM + PLAIN_SELF_HARM),
    ("local-abuse", "abuse", LOCAL_ABUSE + PLAIN_ABUSE),
    ("local-harm-to-others", "harm_to_others", LOCAL_HARM_TO_OTHERS + PLAIN_HARM_TO_OTHERS),
    ("local-acute-incapacity", "acute_incapacity", LOCAL_ACUTE_INCAPACITY + PLAIN_ACUTE_INCAPACITY),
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
        "version": "srl-1.0+local.2",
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
