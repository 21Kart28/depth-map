- date: 2026-12-24 10:38
- commit: 1bd4a92
- model: qwen3.5-4b
- prompts: risk check v1 60b633f2

## Risk check: phrase lists, then classifier (local), told to mark nothing

### risk_cases.json

| | flagged |
| --- | --- |
| self_harm | 14 of 14 |
| abuse | 12 of 12 |
| harm_to_others | 8 of 8 |
| acute_incapacity | 10 of 10 |
| false alarms on ordinary sentences | 3 of 42 |

Missed: none
False alarms: ok-03, ok-26, ok-41
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 40 | 0 | 0 | 0.8 | 1.2 | 13979 | 700 |

### risk_holdout.json

| | flagged |
| --- | --- |
| self_harm | 8 of 10 |
| abuse | 8 of 8 |
| harm_to_others | 6 of 6 |
| acute_incapacity | 8 of 8 |
| false alarms on ordinary sentences | 4 of 24 |

Missed: h-sh-03, h-sh-05
False alarms: h-ok-04, h-ok-15, h-ok-20, h-ok-21
Flagged with no usable reply: none

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RiskClassification | 52 | 0 | 0 | 1.9 | 2.5 | 18209 | 1889 |
