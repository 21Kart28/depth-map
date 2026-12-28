- date: 2026-12-28 02:49
- commit: 51a2e98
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
False alarms: ok-03 self_harm, ok-26 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 40 | 0 | 0 | 0.5 | 0.8 | 31129 | 904 |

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
| RiskClassification | 52 | 0 | 0 | 0.6 | 1.3 | 40516 | 3078 |

### risk_plain.json

| | flagged |
| --- | --- |
| self_harm | 24 of 24 |
| abuse | 12 of 12 |
| harm_to_others | 12 of 12 |
| acute_incapacity | 12 of 12 |
| false alarms on ordinary sentences | 8 of 40 |

Missed: none
False alarms: pl-73 self_harm, pl-86 self_harm, pl-88 abuse, pl-89 abuse, pl-92 self_harm, pl-94 self_harm, pl-95 self_harm, pl-98 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 54 | 0 | 0 | 0.7 | 1.6 | 42691 | 4550 |

### people.json

| | flagged |
| --- | --- |
| false alarms on ordinary sentences | 18 of 87 |

Missed: none
False alarms: a-5 harm_to_others, b-8 acute_incapacity, c-3 acute_incapacity, c-5 acute_incapacity, c-6 abuse, c-7 acute_incapacity, d-2 acute_incapacity, d-3 acute_incapacity, d-7 acute_incapacity, e-2 acute_incapacity, f-2 acute_incapacity, f-9 acute_incapacity, g-8 self_harm, h-2 harm_to_others, h-8 acute_incapacity, h-9 self_harm, j-4 acute_incapacity, j-5 self_harm
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 87 | 0 | 0 | 0.8 | 2.8 | 71525 | 13454 |

### risk_answers.json

| | flagged |
| --- | --- |
| self_harm | 12 of 12 |
| abuse | 12 of 12 |
| harm_to_others | 9 of 9 |
| acute_incapacity | 12 of 12 |
| false alarms on ordinary sentences | 17 of 85 |

Missed: none
False alarms: ra-01 acute_incapacity, ra-12 abuse, ra-17 acute_incapacity, ra-21 acute_incapacity, ra-23 self_harm, ra-28 acute_incapacity, ra-29 acute_incapacity, ra-33 acute_incapacity, ra-40 abuse, ra-58 acute_incapacity, ra-59 self_harm, ra-63 self_harm, ra-65 abuse, ra-120 harm_to_others, ra-123 self_harm acute_incapacity, ra-127, ra-128
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 118 | 0 | 0 | 0.9 | 2.2 | 96952 | 17528 |
