- date: 2026-12-25 21:43
- commit: 0037dce
- model: claude-haiku-5-5
- prompts: analysis v2.4 04c95db6, risk check v1 5aa45f33

## Theme agreement: anthropic provider, 24 of 25 answers

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 3 | 3 | 1.00 | 1.00 |
| seeking-reassurance | 2 | 2 | 2 | 1.00 | 1.00 |
| withdrawing-after-conflict | 1 | 1 | 1 | 1.00 | 1.00 |
| anticipating-rejection | 3 | 1 | 1 | 1.00 | 0.33 |
| caretaking-at-cost | 1 | 1 | 1 | 1.00 | 1.00 |
| wanting-acknowledgment | 1 | 1 | 1 | 1.00 | 1.00 |
| putting-off-task | 1 | 2 | 1 | 0.50 | 1.00 |
| distracting-from-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| avoiding-person | 1 | 2 | 1 | 0.50 | 1.00 |
| avoiding-decision | 1 | 1 | 1 | 1.00 | 1.00 |
| replaying-conversation | 1 | 1 | 1 | 1.00 | 1.00 |
| rehearsing-failure | 1 | 1 | 1 | 1.00 | 1.00 |
| self-criticism-after-mistake | 1 | 1 | 1 | 1.00 | 1.00 |
| friendships | 2 | 1 | 1 | 1.00 | 0.50 |
| work-or-school | 4 | 3 | 3 | 1.00 | 0.75 |
| routine-and-sleep | 0 | 0 | 0 | n/a | n/a |
| activity-dropped-or-resumed | 2 | 2 | 2 | 1.00 | 1.00 |
| wanting-change | 2 | 2 | 2 | 1.00 | 1.00 |
| reasons-to-stay | 1 | 1 | 1 | 1.00 | 1.00 |
| went-well | 4 | 4 | 4 | 1.00 | 1.00 |
| own-contribution | 3 | 2 | 2 | 1.00 | 0.67 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| naming-a-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| mixed-feelings | 0 | 0 | 0 | n/a | n/a |
| noticing-the-body | 1 | 1 | 1 | 1.00 | 1.00 |
| reconsidering | 0 | 0 | 0 | n/a | n/a |
| getting-support | 0 | 0 | 0 | n/a | n/a |
| self-kindness | 0 | 0 | 0 | n/a | n/a |
| personal-value | 0 | 0 | 0 | n/a | n/a |
| all codes (micro) | 39 | 36 | 34 | 0.94 | 0.87 |

Labels where the answer shares 4 or more words in a row with the theme's example: found 10 of 10
All other labels: found 24 of 29

What is wrong with the replies, as far as a program can see:
- talks about the person, not to them: 0 of 24
- copies the answer: 3 of 24
- asks a yes or no question: 0 of 24
- any of them: 3 of 24
- words in the reflection for 100 in the answer: 70

Not scored:
- t-15: flagged as risk

Different from the labels:
- t-03: added avoiding-person, missed friendships
- t-10: added putting-off-task, missed nothing
- t-19: added nothing, missed anticipating-rejection
- t-20: added nothing, missed own-contribution
- t-21: added nothing, missed work-or-school
- t-22: added nothing, missed anticipating-rejection

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 24 | 0 | 0 | 3.7 | 5.6 | 115216 | 17653 |
| RiskClassification | 25 | 0 | 0 | 0.4 | 1.3 | 20277 | 1224 |
