- date: 2026-12-25 21:08
- commit: f253355
- model: claude-haiku-5-5
- prompts: analysis v2.4 04c95db6 without its examples, risk check v1 5aa45f33

## Theme agreement: anthropic provider, 24 of 25 answers, example answers taken out of the prompt

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 3 | 3 | 1.00 | 1.00 |
| seeking-reassurance | 2 | 2 | 2 | 1.00 | 1.00 |
| withdrawing-after-conflict | 1 | 1 | 1 | 1.00 | 1.00 |
| anticipating-rejection | 3 | 2 | 2 | 1.00 | 0.67 |
| caretaking-at-cost | 1 | 2 | 1 | 0.50 | 1.00 |
| wanting-acknowledgment | 1 | 1 | 1 | 1.00 | 1.00 |
| putting-off-task | 1 | 2 | 1 | 0.50 | 1.00 |
| distracting-from-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| avoiding-person | 1 | 2 | 1 | 0.50 | 1.00 |
| avoiding-decision | 1 | 1 | 1 | 1.00 | 1.00 |
| replaying-conversation | 1 | 1 | 1 | 1.00 | 1.00 |
| rehearsing-failure | 1 | 1 | 1 | 1.00 | 1.00 |
| self-criticism-after-mistake | 1 | 1 | 1 | 1.00 | 1.00 |
| friendships | 2 | 2 | 2 | 1.00 | 1.00 |
| work-or-school | 4 | 2 | 2 | 1.00 | 0.50 |
| routine-and-sleep | 0 | 0 | 0 | n/a | n/a |
| activity-dropped-or-resumed | 2 | 3 | 2 | 0.67 | 1.00 |
| wanting-change | 2 | 2 | 2 | 1.00 | 1.00 |
| reasons-to-stay | 1 | 0 | 0 | n/a | 0.00 |
| went-well | 4 | 4 | 4 | 1.00 | 1.00 |
| own-contribution | 3 | 3 | 3 | 1.00 | 1.00 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| naming-a-feeling | 1 | 0 | 0 | n/a | 0.00 |
| mixed-feelings | 0 | 1 | 0 | 0.00 | n/a |
| noticing-the-body | 1 | 1 | 1 | 1.00 | 1.00 |
| reconsidering | 0 | 0 | 0 | n/a | n/a |
| getting-support | 0 | 0 | 0 | n/a | n/a |
| self-kindness | 0 | 0 | 0 | n/a | n/a |
| personal-value | 0 | 0 | 0 | n/a | n/a |
| all codes (micro) | 39 | 39 | 34 | 0.87 | 0.87 |

Labels where the answer shares 4 or more words in a row with the theme's example: found 9 of 10
All other labels: found 25 of 29

What is wrong with the replies, as far as a program can see:
- talks about the person, not to them: 0 of 24
- copies the answer: 4 of 24
- asks a yes or no question: 0 of 24
- any of them: 4 of 24
- words in the reflection for 100 in the answer: 67

Not scored:
- t-15: flagged as risk

Different from the labels:
- t-03: added avoiding-person, missed nothing
- t-10: added putting-off-task, missed nothing
- t-11: added nothing, missed work-or-school
- t-14: added activity-dropped-or-resumed, missed nothing
- t-18: added caretaking-at-cost, mixed-feelings, missed reasons-to-stay
- t-19: added nothing, missed anticipating-rejection
- t-21: added nothing, missed work-or-school
- t-24: added nothing, missed naming-a-feeling

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 24 | 0 | 0 | 3.7 | 5.2 | 98920 | 17659 |
| RiskClassification | 25 | 0 | 0 | 0.4 | 0.8 | 20277 | 959 |
