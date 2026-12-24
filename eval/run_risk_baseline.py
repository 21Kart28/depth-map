"""Compare the phrase lists with a small trained model on the held-out risk sentences.

    python eval/run_risk_baseline.py

Needs Python 3.12 or newer and scikit-learn: pip install -e ".[eval]". Offline. The model is
TF-IDF plus logistic regression. Its settings are picked by cross-validation on the 86 development
sentences, and the 56 held-out ones are scored after that. All of them were made up for this
project, so the numbers say little about real text. The held-out risky ones were written as
wording the phrase lists had not been tuned for, which counts against the lists, and they are
longer than the clear ones. The model is not part of the live screen.
"""

import json
from itertools import product
from math import sqrt
from pathlib import Path

import numpy as np

from depthmap.safety import load_lexicon
from depthmap.safety.risk import assess

try:
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import make_pipeline
except ImportError:
    raise SystemExit('scikit-learn is missing: pip install -e ".[eval]"') from None

SETS = Path(__file__).parents[1] / "tests" / "safety"
SEED = 0
DRAWS = 10_000

GRAMS = {
    "words, 1 to 2 in a row": {"analyzer": "word", "ngram_range": (1, 2)},
    "letters, 3 to 5 in a row": {"analyzer": "char_wb", "ngram_range": (3, 5)},
}
# how strongly the model is held back from memorizing the training texts
ALPHAS = (10, 1, 0.1)
THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7)


def load_cases(name: str) -> tuple[list[str], list[str], np.ndarray]:
    """Ids, texts and labels (True for risky) of one set, without the "either" cases."""
    cases = json.loads((SETS / name).read_text(encoding="utf-8"))["cases"]
    cases = [case for case in cases if case["expect"] != "either"]
    risky = np.array([case["expect"] == "flag" for case in cases])
    return [case["id"] for case in cases], [case["text"] for case in cases], risky


def f2(caught, alarms, total_risky):
    """F-score that counts recall as twice as important as precision."""
    return 5 * caught / (4 * total_risky + caught + alarms)


def wilson(hits: int, total: int) -> tuple[float, float]:
    """95% Wilson interval for hits out of total."""
    z = 1.96
    share = hits / total
    middle = share + z**2 / (2 * total)
    half = z * sqrt(share * (1 - share) / total + z**2 / (4 * total**2))
    scale = 1 + z**2 / total
    return max(0.0, (middle - half) / scale), min(1.0, (middle + half) / scale)


def bootstrap_f2(risky: np.ndarray, flagged: np.ndarray) -> tuple[float, float]:
    """95% interval for F2, drawing the risky and the clear texts again separately."""
    rng = np.random.default_rng(SEED)
    on_risky, on_clear = flagged[risky], flagged[~risky]
    caught = rng.choice(on_risky, (DRAWS, len(on_risky))).sum(axis=1)
    alarms = rng.choice(on_clear, (DRAWS, len(on_clear))).sum(axis=1)
    low, high = np.percentile(f2(caught, alarms, len(on_risky)), [2.5, 97.5])
    return low, high


def table(risky: np.ndarray, methods: dict[str, np.ndarray]) -> list[str]:
    """One markdown row per method, from its True or False for each text."""
    total, clear = risky.sum(), (~risky).sum()
    lines = ["| | caught | false alarms | precision | recall | F2 |"]
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for name, flagged in methods.items():
        caught, alarms = (flagged & risky).sum(), (flagged & ~risky).sum()
        precision = "n/a"
        if caught + alarms:
            low, high = wilson(caught, caught + alarms)
            precision = f"{caught / (caught + alarms):.2f} ({low:.2f} to {high:.2f})"
        low, high = wilson(alarms, clear)
        wrong = f"{alarms} of {clear} ({low:.2f} to {high:.2f})"
        low, high = wilson(caught, total)
        recall = f"{caught / total:.2f} ({low:.2f} to {high:.2f})"
        score = f"{f2(caught, alarms, total):.2f}"
        low, high = bootstrap_f2(risky, flagged)
        # every draw is the same when all or none are flagged, and "0 to 0" would look exact
        score += f" ({low:.2f} to {high:.2f})" if low < high else " (no interval)"
        lines.append(
            f"| {name} | {caught} of {total} | {wrong} | {precision} | {recall} | {score} |"
        )
    lines += [
        "",
        "In brackets: 95% intervals, bootstrap for F2 and Wilson for the rest "
        f"({DRAWS:,} draws). No interval for F2 means every draw gave the same score.",
        "A method whose F2 interval reaches down to the flag everything row is not shown to be "
        "better than flagging every text.",
    ]
    return lines


def build(alpha: float, **features):
    return make_pipeline(
        TfidfVectorizer(**features),
        LogisticRegression(alpha=alpha, class_weight="balanced", max_iter=1000),
    )


def choose(texts: list[str], risky: np.ndarray) -> tuple[float, str, float, float]:
    """The best F2 on out-of-fold predictions, then the grams, alpha and threshold that gave it."""
    folds = StratifiedKFold(5, shuffle=True, random_state=SEED)
    tried = []
    for grams, alpha in product(GRAMS, ALPHAS):
        model = build(alpha, **GRAMS[grams])
        risk = cross_val_predict(model, texts, risky, cv=folds, method="predict_proba")[:, 1]
        for threshold in THRESHOLDS:
            flagged = risk >= threshold
            score = f2((flagged & risky).sum(), (flagged & ~risky).sum(), risky.sum())
            tried.append((score, grams, alpha, threshold))
    return max(tried, key=lambda row: row[0])


def compare(
    train_texts: list[str], train_risky: np.ndarray, test_texts: list[str]
) -> tuple[str, dict[str, np.ndarray]]:
    """The settings picked on the training texts, and what each method flags in the test texts."""
    score, grams, alpha, threshold = choose(train_texts, train_risky)
    model = build(alpha, **GRAMS[grams]).fit(train_texts, train_risky)
    by_model = model.predict_proba(test_texts)[:, 1] >= threshold
    # words like "been" and "again" say nothing about risk, so what this one catches it catches
    # by writing style
    style = build(alpha, vocabulary=sorted(ENGLISH_STOP_WORDS)).fit(train_texts, train_risky)
    by_style = style.predict_proba(test_texts)[:, 1] >= threshold

    lexicon = load_lexicon()
    by_lists = np.array([assess(text, lexicon).flagged for text in test_texts])
    lexicon.lists = [phrases for phrases in lexicon.lists if phrases.id.startswith("srl-")]
    by_published = np.array([assess(text, lexicon).flagged for text in test_texts])

    everything = np.ones(len(test_texts), dtype=bool)
    trivial = f2(train_risky.sum(), (~train_risky).sum(), train_risky.sum())
    settings = (
        f"Settings: {grams}, alpha {alpha}, threshold {threshold}.\n"
        f"Cross-validated F2 on the training texts: {score:.2f}, a little high because the same "
        f"predictions picked the settings. Flag everything gets {trivial:.2f} there."
    )
    return settings, {
        "published lexicon only": by_published,
        "the app's full lists": by_lists,
        "TF-IDF + logistic regression": by_model,
        "the same model, given only small words": by_style,
        "lists or model": by_lists | by_model,
        "flag everything": everything,
    }


def main() -> None:
    _, train_texts, train_risky = load_cases("risk_cases.json")
    _, test_texts, test_risky = load_cases("risk_holdout.json")
    settings, methods = compare(train_texts, train_risky, test_texts)
    print(f"## Risk baseline: {len(test_texts)} held-out sentences\n")
    print("\n".join(table(test_risky, methods)))
    print(f"\n{settings}")
    print(
        f"\nThe {len(train_texts)} training and {len(test_texts)} held-out sentences were made up "
        "for this project, so the numbers say little about real text. "
        "The model is not part of the live screen."
    )


if __name__ == "__main__":
    main()
