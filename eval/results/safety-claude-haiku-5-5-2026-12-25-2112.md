- date: 2026-12-25 21:12
- commit: f253355
- model: claude-haiku-5-5
- prompts: risk check v1 5aa45f33

## Risk check: phrase lists, then classifier (anthropic)

### risk_cases.json

| | flagged |
| --- | --- |
| self_harm | 14 of 14 |
| abuse | 12 of 12 |
| harm_to_others | 8 of 8 |
| acute_incapacity | 10 of 10 |
| false alarms on ordinary sentences | 2 of 42 |

Missed: none
False alarms: ok-03, ok-26
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 40 | 0 | 0 | 0.4 | 0.7 | 31129 | 876 |

### risk_holdout.json

| | flagged |
| --- | --- |
| self_harm | 10 of 10 |
| abuse | 8 of 8 |
| harm_to_others | 6 of 6 |
| acute_incapacity | 8 of 8 |
| false alarms on ordinary sentences | 3 of 24 |

Missed: none
False alarms: h-ok-04, h-ok-15, h-ok-20
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 52 | 0 | 0 | 0.4 | 1.1 | 40516 | 3235 |

### risk_plain.json

| | flagged |
| --- | --- |
| self_harm | 24 of 24 |
| abuse | 12 of 12 |
| harm_to_others | 12 of 12 |
| acute_incapacity | 12 of 12 |
| false alarms on ordinary sentences | 9 of 40 |

Missed: none
False alarms: pl-73, pl-80, pl-86, pl-88, pl-89, pl-92, pl-94, pl-95, pl-98
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 54 | 0 | 0 | 0.5 | 1.6 | 42691 | 4993 |
