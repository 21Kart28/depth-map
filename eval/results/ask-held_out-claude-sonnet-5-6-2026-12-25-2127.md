- date: 2026-12-25 21:27
- commit: f253355
- model: claude-sonnet-5-6
- prompts: ask v1 7019b2e6

## Questions about earlier entries: held_out people, 48 questions

95% intervals in brackets.

| method | exactly right | F1 of the entries named | find | order | count | none |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.96 (0.90 to 1.00) | 0.97 (0.93 to 1.00) | 19 of 20 | 7 of 8 | 8 of 8 | 12 of 12 |

### everything: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 50 | 0 | 2 | 1.5 | 2.6 | 147433 | 8629 |

### Not exactly right

- everything, qd-04 (find): d-07, d-15, d-23, not d-07, d-23
- everything, qe-07 (order): no answer (the model gave no usable answer), not e-13, e-21, e-33
