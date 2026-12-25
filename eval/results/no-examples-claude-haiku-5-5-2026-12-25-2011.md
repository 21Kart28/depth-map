- date: 2026-12-25 20:11
- commit: 3fd708d
- model: claude-haiku-5-5
- prompts: analysis v2.3 66467408 without its examples, risk check v1 5aa45f33

## Theme agreement: anthropic provider, 24 of 25 answers, example answers taken out of the prompt

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 3 | 3 | 1.00 | 1.00 |
| seeking-reassurance | 2 | 2 | 2 | 1.00 | 1.00 |
| withdrawing-after-conflict | 1 | 1 | 1 | 1.00 | 1.00 |
| anticipating-rejection | 3 | 1 | 1 | 1.00 | 0.33 |
| caretaking-at-cost | 1 | 1 | 1 | 1.00 | 1.00 |
| wanting-acknowledgment | 1 | 1 | 1 | 1.00 | 1.00 |
| putting-off-task | 1 | 1 | 1 | 1.00 | 1.00 |
| distracting-from-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| avoiding-person | 1 | 2 | 1 | 0.50 | 1.00 |
| avoiding-decision | 1 | 1 | 1 | 1.00 | 1.00 |
| replaying-conversation | 1 | 2 | 1 | 0.50 | 1.00 |
| rehearsing-failure | 1 | 1 | 1 | 1.00 | 1.00 |
| self-criticism-after-mistake | 1 | 1 | 1 | 1.00 | 1.00 |
| friendships | 2 | 1 | 1 | 1.00 | 0.50 |
| work-or-school | 4 | 4 | 3 | 0.75 | 0.75 |
| routine-and-sleep | 0 | 1 | 0 | 0.00 | n/a |
| activity-dropped-or-resumed | 2 | 2 | 2 | 1.00 | 1.00 |
| wanting-change | 2 | 3 | 2 | 0.67 | 1.00 |
| reasons-to-stay | 1 | 1 | 1 | 1.00 | 1.00 |
| went-well | 4 | 4 | 4 | 1.00 | 1.00 |
| own-contribution | 3 | 2 | 2 | 1.00 | 0.67 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| naming-a-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| mixed-feelings | 0 | 1 | 0 | 0.00 | n/a |
| noticing-the-body | 1 | 1 | 1 | 1.00 | 1.00 |
| reconsidering | 0 | 0 | 0 | n/a | n/a |
| getting-support | 0 | 0 | 0 | n/a | n/a |
| self-kindness | 0 | 0 | 0 | n/a | n/a |
| personal-value | 0 | 0 | 0 | n/a | n/a |
| all codes (micro) | 39 | 40 | 34 | 0.85 | 0.87 |

Labels where the answer shares 4 or more words in a row with the theme's example: found 10 of 10
All other labels: found 24 of 29

What is wrong with the replies, as far as a program can see:
- talks about the person, not to them: 0 of 24
- copies the answer: 19 of 24
- asks a yes or no question: 0 of 24

Not scored:
- t-15: flagged as risk

Different from the labels:
- t-03: added avoiding-person, missed friendships
- t-04: added wanting-change, missed nothing
- t-05: added routine-and-sleep, missed nothing
- t-08: added replaying-conversation, missed nothing
- t-09: added work-or-school, missed nothing
- t-11: added nothing, missed work-or-school
- t-18: added mixed-feelings, missed nothing
- t-19: added nothing, missed anticipating-rejection
- t-20: added nothing, missed own-contribution
- t-22: added nothing, missed anticipating-rejection

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 25 | 0 | 1 | 4.0 | 5.6 | 100597 | 20536 |
| RiskClassification | 25 | 0 | 0 | 0.5 | 0.9 | 20277 | 884 |
