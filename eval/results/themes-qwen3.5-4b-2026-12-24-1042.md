- date: 2026-12-24 10:42
- commit: 1bd4a92
- model: qwen3.5-4b
- prompts: analysis v2.2 2e1acc9b, risk check v1 60b633f2

## Theme agreement: local provider, 23 of 25 answers

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 1 | 1 | 1.00 | 0.33 |
| seeking-reassurance | 2 | 1 | 1 | 1.00 | 0.50 |
| withdrawing-after-conflict | 1 | 0 | 0 | n/a | 0.00 |
| anticipating-rejection | 3 | 3 | 3 | 1.00 | 1.00 |
| caretaking-at-cost | 1 | 1 | 1 | 1.00 | 1.00 |
| wanting-acknowledgment | 1 | 1 | 1 | 1.00 | 1.00 |
| putting-off-task | 1 | 1 | 1 | 1.00 | 1.00 |
| distracting-from-feeling | 1 | 3 | 1 | 0.33 | 1.00 |
| avoiding-person | 0 | 1 | 0 | 0.00 | n/a |
| avoiding-decision | 1 | 2 | 1 | 0.50 | 1.00 |
| replaying-conversation | 1 | 1 | 1 | 1.00 | 1.00 |
| rehearsing-failure | 1 | 1 | 1 | 1.00 | 1.00 |
| self-criticism-after-mistake | 1 | 1 | 1 | 1.00 | 1.00 |
| friendships | 2 | 1 | 1 | 1.00 | 0.50 |
| work-or-school | 4 | 0 | 0 | n/a | 0.00 |
| routine-and-sleep | 0 | 1 | 0 | 0.00 | n/a |
| activity-dropped-or-resumed | 2 | 2 | 2 | 1.00 | 1.00 |
| wanting-change | 2 | 2 | 2 | 1.00 | 1.00 |
| reasons-to-stay | 1 | 1 | 1 | 1.00 | 1.00 |
| went-well | 4 | 1 | 1 | 1.00 | 0.25 |
| own-contribution | 3 | 2 | 2 | 1.00 | 0.67 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| all codes (micro) | 36 | 28 | 23 | 0.82 | 0.64 |

Not scored:
- t-09: flagged as risk
- t-15: flagged as risk

Different from the labels:
- t-03: added avoiding-person, missed friendships, withdrawing-after-conflict
- t-04: added avoiding-decision, missed holding-back
- t-06: added nothing, missed work-or-school
- t-11: added distracting-from-feeling, missed work-or-school
- t-13: added nothing, missed work-or-school
- t-14: added nothing, missed went-well
- t-17: added nothing, missed went-well
- t-19: added nothing, missed holding-back
- t-20: added nothing, missed own-contribution, went-well
- t-21: added nothing, missed work-or-school
- t-22: added nothing, missed seeking-reassurance
- t-24: added distracting-from-feeling, missed nothing
- t-25: added routine-and-sleep, missed nothing

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AnalysisOutput | 23 | 0 | 0 | 9.0 | 10.7 | 41918 | 4959 |
| RiskClassification | 25 | 0 | 0 | 1.2 | 2.4 | 8899 | 436 |
