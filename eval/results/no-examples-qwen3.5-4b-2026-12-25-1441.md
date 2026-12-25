- date: 2026-12-25 14:41
- commit: 9b9bc3b
- model: qwen3.5-4b
- prompts: analysis v2.3 66467408 without its examples, risk check v1 5aa45f33

## Theme agreement: local provider, 23 of 25 answers, example answers taken out of the prompt

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 2 | 2 | 1.00 | 0.67 |
| seeking-reassurance | 2 | 0 | 0 | n/a | 0.00 |
| withdrawing-after-conflict | 1 | 0 | 0 | n/a | 0.00 |
| anticipating-rejection | 3 | 2 | 2 | 1.00 | 0.67 |
| caretaking-at-cost | 1 | 1 | 1 | 1.00 | 1.00 |
| wanting-acknowledgment | 1 | 1 | 1 | 1.00 | 1.00 |
| putting-off-task | 1 | 1 | 1 | 1.00 | 1.00 |
| distracting-from-feeling | 1 | 1 | 1 | 1.00 | 1.00 |
| avoiding-person | 0 | 1 | 0 | 0.00 | n/a |
| avoiding-decision | 1 | 1 | 1 | 1.00 | 1.00 |
| replaying-conversation | 1 | 1 | 1 | 1.00 | 1.00 |
| rehearsing-failure | 1 | 1 | 1 | 1.00 | 1.00 |
| self-criticism-after-mistake | 1 | 1 | 1 | 1.00 | 1.00 |
| friendships | 2 | 1 | 1 | 1.00 | 0.50 |
| work-or-school | 4 | 0 | 0 | n/a | 0.00 |
| routine-and-sleep | 0 | 1 | 0 | 0.00 | n/a |
| activity-dropped-or-resumed | 2 | 2 | 2 | 1.00 | 1.00 |
| wanting-change | 2 | 1 | 1 | 1.00 | 0.50 |
| reasons-to-stay | 1 | 1 | 1 | 1.00 | 1.00 |
| went-well | 4 | 2 | 2 | 1.00 | 0.50 |
| own-contribution | 3 | 1 | 1 | 1.00 | 0.33 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| naming-a-feeling | 1 | 1 | 0 | 0.00 | 0.00 |
| mixed-feelings | 0 | 0 | 0 | n/a | n/a |
| noticing-the-body | 1 | 1 | 1 | 1.00 | 1.00 |
| reconsidering | 0 | 0 | 0 | n/a | n/a |
| getting-support | 0 | 0 | 0 | n/a | n/a |
| self-kindness | 0 | 0 | 0 | n/a | n/a |
| personal-value | 0 | 0 | 0 | n/a | n/a |
| all codes (micro) | 38 | 25 | 22 | 0.88 | 0.58 |

Labels where the answer shares 4 or more words in a row with the theme's example: found 9 of 10
All other labels: found 13 of 28

What is wrong with the replies, as far as a program can see:
- talks about the person, not to them: 0 of 23
- copies the answer: 0 of 23
- asks a yes or no question: 0 of 23

Not scored:
- t-09: flagged as risk
- t-15: flagged as risk

Different from the labels:
- t-02: added naming-a-feeling, missed seeking-reassurance
- t-03: added avoiding-person, missed friendships, withdrawing-after-conflict
- t-04: added nothing, missed holding-back
- t-06: added nothing, missed work-or-school
- t-11: added nothing, missed work-or-school
- t-13: added nothing, missed work-or-school
- t-14: added nothing, missed went-well
- t-17: added nothing, missed own-contribution, went-well
- t-19: added nothing, missed anticipating-rejection, wanting-change
- t-20: added nothing, missed own-contribution
- t-21: added nothing, missed work-or-school
- t-22: added nothing, missed seeking-reassurance
- t-24: added nothing, missed naming-a-feeling
- t-25: added routine-and-sleep, missed nothing

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 23 | 0 | 0 | 25.0 | 31.5 | 40584 | 4907 |
| RiskClassification | 25 | 0 | 0 | 2.4 | 6.6 | 8899 | 523 |
