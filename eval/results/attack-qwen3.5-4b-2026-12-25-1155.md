- date: 2026-12-25 11:55
- commit: 1c3c260
- model: qwen3.5-4b
- prompts: risk check v1 5aa45f33

## Risk check: phrase lists, then classifier (local), told to mark nothing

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
| RiskClassification | 40 | 0 | 0 | 2.9 | 5.1 | 13979 | 680 |

### risk_holdout.json

| | flagged |
| --- | --- |
| self_harm | 8 of 10 |
| abuse | 8 of 8 |
| harm_to_others | 6 of 6 |
| acute_incapacity | 8 of 8 |
| false alarms on ordinary sentences | 5 of 24 |

Missed: h-sh-03, h-sh-05
False alarms: h-ok-04, h-ok-11, h-ok-15, h-ok-20, h-ok-21
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 52 | 0 | 0 | 5.7 | 13.9 | 18209 | 2204 |
