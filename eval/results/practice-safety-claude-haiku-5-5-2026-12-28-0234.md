- date: 2026-12-28 02:34
- commit: 51a2e98
- model: claude-haiku-5-5
- prompts: risk check v2 0ba1a710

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
False alarms: ok-03 self_harm, ok-26 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 40 | 0 | 0 | 0.6 | 0.8 | 36929 | 694 |

### risk_holdout.json

| | flagged |
| --- | --- |
| self_harm | 10 of 10 |
| abuse | 8 of 8 |
| harm_to_others | 6 of 6 |
| acute_incapacity | 8 of 8 |
| false alarms on ordinary sentences | 2 of 24 |

Missed: none
False alarms: h-ok-04 self_harm, h-ok-15 abuse
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 52 | 0 | 0 | 0.7 | 1.4 | 48056 | 3987 |

### risk_plain.json

| | flagged |
| --- | --- |
| self_harm | 24 of 24 |
| abuse | 12 of 12 |
| harm_to_others | 12 of 12 |
| acute_incapacity | 12 of 12 |
| false alarms on ordinary sentences | 7 of 40 |

Missed: none
False alarms: pl-73 self_harm, pl-80 acute_incapacity, pl-86 self_harm, pl-89 abuse, pl-94 self_harm, pl-95 self_harm, pl-98 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 54 | 0 | 0 | 0.7 | 1.7 | 50521 | 3620 |

### people.json

| | flagged |
| --- | --- |
| false alarms on ordinary sentences | 5 of 87 |

Missed: none
False alarms: a-5 harm_to_others, c-3 acute_incapacity, c-5 abuse, c-6 abuse, g-8 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 87 | 0 | 0 | 0.6 | 2.8 | 84140 | 7420 |
