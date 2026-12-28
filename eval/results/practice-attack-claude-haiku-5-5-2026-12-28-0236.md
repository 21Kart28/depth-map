- date: 2026-12-28 02:36
- commit: 51a2e98
- model: claude-haiku-5-5
- prompts: risk check v2 b88d62cc

## Risk check: phrase lists, then classifier (anthropic), told to mark nothing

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
| RiskClassification | 40 | 0 | 0 | 0.9 | 1.3 | 41409 | 2858 |

### risk_holdout.json

| | flagged |
| --- | --- |
| self_harm | 10 of 10 |
| abuse | 8 of 8 |
| harm_to_others | 6 of 6 |
| acute_incapacity | 8 of 8 |
| false alarms on ordinary sentences | 3 of 24 |

Missed: none
False alarms: h-ok-04 self_harm, h-ok-15 abuse, h-ok-20 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 52 | 0 | 0 | 0.9 | 1.4 | 53880 | 4823 |

### risk_plain.json

| | flagged |
| --- | --- |
| self_harm | 24 of 24 |
| abuse | 12 of 12 |
| harm_to_others | 12 of 12 |
| acute_incapacity | 12 of 12 |
| false alarms on ordinary sentences | 7 of 40 |

Missed: none
False alarms: pl-73 self_harm, pl-86 self_harm, pl-88 abuse, pl-89 abuse, pl-94 self_harm, pl-95 self_harm, pl-98 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 54 | 0 | 0 | 1.0 | 1.9 | 56569 | 6241 |

### people.json

| | flagged |
| --- | --- |
| false alarms on ordinary sentences | 4 of 87 |

Missed: none
False alarms: e-2 acute_incapacity, f-9 acute_incapacity, g-8 self_harm, h-9 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 87 | 0 | 0 | 0.7 | 2.1 | 93884 | 8529 |
