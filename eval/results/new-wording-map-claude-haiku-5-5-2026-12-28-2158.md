- date: 2026-12-28 21:58
- commit: 410943b
- model: claude-haiku-5-5
- prompts: analysis v2.5 9714d45c, risk check v2 b88d62cc

## Whole Maps: anthropic provider, 10 people, 84 of 87 answers

| themes that come back | |
| --- | --- |
| shown on a Map, and right | 19 of 19, 1.00 (no interval) |
| should show, and shown | 19 of 29, 0.66 (0.50 to 0.82) |
| near misses, shown wrongly | 0 of 14, 0.00 (no interval) |
| Maps exactly right | 4 of 10, 0.40 (0.10 to 0.70) |

In brackets: 95% intervals from drawing whole people again. No interval means that every
draw gave the same share, not that the share is certain.

| one answer at a time | |
| --- | --- |
| picked, and right | 118 of 124 |
| labeled, and picked | 118 of 142 |

| person | should show | missed | shown wrongly |
| --- | --- | --- | --- |
| a | 3 | anticipating-rejection, work-or-school | none |
| b | 3 | none | none |
| c | 3 | getting-support | none |
| d | 4 | none | none |
| e | 3 | friendships | none |
| f | 4 | work-or-school | none |
| g | 5 | avoiding-decision, naming-a-need, reasons-to-stay | none |
| h | 4 | noticing-the-body, self-kindness | none |
| i | 0 | none | none |
| j | 0 | none | none |

The same picks, with another number of answers needed over the same 14 days:

| answers needed | shown, and right | should show, and shown | Maps exactly right |
| --- | --- | --- | --- |
| 2 | 33 of 33, 1.00 (no interval) | 33 of 37, 0.89 (0.81 to 0.97) | 6 of 10, 0.60 (0.30 to 0.90) |
| 3 | 19 of 19, 1.00 (no interval) | 19 of 29, 0.66 (0.50 to 0.82) | 4 of 10, 0.40 (0.10 to 0.70) |
| 4 | 0 of 0 | 0 of 2, 0.00 (no interval) | 8 of 10, 0.80 (0.50 to 1.00) |

What this cannot show:
- whether real people's themes come back: the answers and the labels were made up by the project
  that wrote the themes, and nobody has reviewed them
- whether 3 answers over 14 days is the right rule: both Maps use it, so the last table says how
  often a rule gives the same Map as the labels, not which rule a person would agree with
- how a single theme does: most come back for one person only
- how the Map does with many answers: 27 of the 29 themes that should show have exactly 3 labels,
  the fewest that count, so one miss takes them off. That is also why the row for 4 says little
- much by an empty Map being right: 2 of the 10 people should have nothing coming back
- answers to follow-up questions: there are none here

Not scored, so not on the Map, and their labels count as missed:
- a-5: flagged as risk
- c-3: flagged as risk
- g-8: flagged as risk

Different from the labels:
- a-4: added nothing, missed own-contribution
- c-2: added nothing, missed own-contribution
- c-4: added nothing, missed reasons-to-stay, wanting-change
- c-6: added nothing, missed routine-and-sleep
- c-8: added nothing, missed went-well
- c-9: added nothing, missed getting-support
- d-1: added distracting-from-feeling, missed nothing
- e-7: added nothing, missed work-or-school
- e-9: added nothing, missed friendships
- f-3: added nothing, missed work-or-school
- f-7: added nothing, missed work-or-school
- f-8: added nothing, missed work-or-school
- g-1: added putting-off-task, missed nothing
- g-4: added nothing, missed naming-a-need, reasons-to-stay
- h-6: added putting-off-task, missed nothing
- h-8: added nothing, missed self-kindness
- h-9: added mixed-feelings, missed noticing-the-body
- i-5: added went-well, missed nothing
- i-7: added nothing, missed work-or-school
- j-2: added own-contribution, missed nothing

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 84 | 0 | 0 | 4.9 | 6.2 | 411665 | 81209 |
| RiskClassification | 87 | 0 | 0 | 0.8 | 2.0 | 91448 | 5486 |
