- date: 2026-12-28 21:47
- commit: 410943b
- model: claude-haiku-5-5
- prompts: analysis v2.5 9714d45c, risk check v2 b88d62cc

## Theme agreement: anthropic provider, 25 of 25 answers

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 3 | 3 | 1.00 | 1.00 |
| seeking-reassurance | 2 | 2 | 2 | 1.00 | 1.00 |
| withdrawing-after-conflict | 1 | 1 | 1 | 1.00 | 1.00 |
| anticipating-rejection | 3 | 2 | 2 | 1.00 | 0.67 |
| caretaking-at-cost | 1 | 1 | 1 | 1.00 | 1.00 |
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
| routine-and-sleep | 1 | 1 | 1 | 1.00 | 1.00 |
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
| all codes (micro) | 40 | 38 | 36 | 0.95 | 0.90 |

Labels where the answer shares 4 or more words in a row with the theme's example: found 10 of 10
All other labels: found 26 of 30

What is wrong with the replies, as far as a program can see:
- talks about the person, not to them: 0 of 25
- copies the answer: 4 of 25
- asks a yes or no question: 0 of 25
- any of them: 4 of 25
- adds a but, yet, still or even though: 0 of 25
- the question starts with "What did you notice": 0 of 25
- words in the reflection for 100 in the answer: 78

Not scored:
none

Different from the labels:
- t-03: added avoiding-person, missed nothing
- t-10: added putting-off-task, missed nothing
- t-11: added nothing, missed work-or-school
- t-20: added nothing, missed own-contribution
- t-21: added nothing, missed work-or-school
- t-22: added nothing, missed anticipating-rejection

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 25 | 0 | 0 | 4.0 | 5.0 | 122276 | 18971 |
| RiskClassification | 25 | 0 | 0 | 0.8 | 1.0 | 26002 | 537 |
