- date: 2026-12-25 21:20
- commit: f253355
- model: claude-haiku-5-5
- prompts: ask v1 7019b2e6

## Questions about earlier entries: held_out people, 48 questions

95% intervals in brackets.

| method | exactly right | F1 of the entries named | find | order | count | none |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.79 (0.67 to 0.90) | 0.88 (0.79 to 0.96) | 18 of 20 | 6 of 8 | 5 of 8 | 9 of 12 |
| one search, by words | 0.29 (0.17 to 0.42) | 0.55 (0.43 to 0.66) | 3 of 20 | 1 of 8 | 0 of 8 | 10 of 12 |
| one search, by meaning | 0.54 (0.40 to 0.69) | 0.75 (0.64 to 0.85) | 14 of 20 | 3 of 8 | 0 of 8 | 9 of 12 |
| steps, by meaning | 0.79 (0.67 to 0.90) | 0.89 (0.81 to 0.96) | 17 of 20 | 8 of 8 | 3 of 8 | 10 of 12 |

### everything: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 53 | 0 | 5 | 1.0 | 3.6 | 154825 | 12615 |

### one search, by words: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 51 | 0 | 3 | 0.9 | 1.6 | 42830 | 5094 |

### one search, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 51 | 0 | 3 | 0.9 | 2.4 | 42850 | 7092 |

### steps, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 8 | 0 | 0 | 2.0 | 3.1 | 15161 | 2981 |
| Step | 109 | 0 | 33 | 1.3 | 2.8 | 168948 | 27356 |

### Not exactly right

- everything, qd-01 (find): nothing, not d-10
- everything, qd-03 (find): d-11, d-28, not d-28
- everything, qd-10 (none): d-35, not nothing
- everything, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- everything, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- everything, qe-10 (none): e-29, not nothing
- everything, qe-11 (none): no answer (the model gave no usable answer), not nothing
- everything, qf-08 (count): f-09, not f-02, f-09, f-21, f-22, f-34
- everything, qg-06 (order): g-01, g-09, g-34, not g-01, g-09, g-21, g-34
- everything, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
- one search, by words, qd-02 (find): nothing, not d-31
- one search, by words, qd-03 (find): nothing, not d-28
- one search, by words, qd-04 (find): d-07, d-15, not d-07, d-23
- one search, by words, qd-05 (find): d-09, not d-09, d-33
- one search, by words, qd-06 (order): d-03, not d-03, d-13, d-21
- one search, by words, qd-08 (count): d-02, d-20, not d-02, d-16, d-20, d-27
- one search, by words, qd-09 (count): d-06, not d-06, d-30, d-35
- one search, by words, qd-11 (none): d-23, not nothing
- one search, by words, qe-01 (find): nothing, not e-08
- one search, by words, qe-02 (find): nothing, not e-26
- one search, by words, qe-03 (find): nothing, not e-12
- one search, by words, qe-04 (find): nothing, not e-34
- one search, by words, qe-05 (find): e-10, not e-10, e-24
- one search, by words, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- one search, by words, qe-07 (order): e-21, e-33, not e-13, e-21, e-33
- one search, by words, qe-08 (count): e-03, e-18, not e-03, e-18, e-25, e-36
- one search, by words, qe-09 (count): e-33, e-35, not e-09, e-35
- one search, by words, qe-11 (none): no answer (the model gave no usable answer), not nothing
- one search, by words, qf-01 (find): nothing, not f-19
- one search, by words, qf-02 (find): nothing, not f-12
- one search, by words, qf-03 (find): nothing, not f-32
- one search, by words, qf-04 (find): nothing, not f-03, f-30
- one search, by words, qf-06 (order): f-07, f-18, not f-07, f-18, f-33
- one search, by words, qf-07 (order): f-08, f-31, not f-08, f-20, f-31
- one search, by words, qf-08 (count): f-09, not f-02, f-09, f-21, f-22, f-34
- one search, by words, qf-09 (count): f-14, not f-14, f-26
- one search, by words, qg-01 (find): nothing, not g-33
- one search, by words, qg-02 (find): nothing, not g-31
- one search, by words, qg-03 (find): nothing, not g-36
- one search, by words, qg-05 (find): g-08, g-29, not g-08, g-19, g-29
- one search, by words, qg-06 (order): g-01, g-09, g-21, not g-01, g-09, g-21, g-34
- one search, by words, qg-07 (order): g-06, g-17, not g-06, g-17, g-32
- one search, by words, qg-08 (count): g-05, not g-05, g-14, g-26, g-31
- one search, by words, qg-09 (count): g-16, not g-02, g-16, g-28
- one search, by meaning, qd-01 (find): nothing, not d-10
- one search, by meaning, qd-04 (find): d-07, d-15, d-23, not d-07, d-23
- one search, by meaning, qd-06 (order): nothing, not d-03, d-13, d-21
- one search, by meaning, qd-08 (count): d-02, d-16, d-20, d-33, not d-02, d-16, d-20, d-27
- one search, by meaning, qd-09 (count): d-30, d-35, not d-06, d-30, d-35
- one search, by meaning, qd-10 (none): d-35, not nothing
- one search, by meaning, qd-11 (none): d-23, not nothing
- one search, by meaning, qe-05 (find): e-10, not e-10, e-24
- one search, by meaning, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- one search, by meaning, qe-07 (order): e-21, e-33, not e-13, e-21, e-33
- one search, by meaning, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- one search, by meaning, qe-09 (count): e-09, not e-09, e-35
- one search, by meaning, qe-11 (none): no answer (the model gave no usable answer), not nothing
- one search, by meaning, qf-02 (find): nothing, not f-12
- one search, by meaning, qf-07 (order): f-08, f-31, not f-08, f-20, f-31
- one search, by meaning, qf-08 (count): f-09, f-21, f-22, not f-02, f-09, f-21, f-22, f-34
- one search, by meaning, qf-09 (count): nothing, not f-14, f-26
- one search, by meaning, qg-01 (find): nothing, not g-33
- one search, by meaning, qg-05 (find): g-08, g-19, not g-08, g-19, g-29
- one search, by meaning, qg-07 (order): nothing, not g-06, g-17, g-32
- one search, by meaning, qg-08 (count): g-05, g-14, g-26, not g-05, g-14, g-26, g-31
- one search, by meaning, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
- steps, by meaning, qd-01 (find): nothing, not d-10
- steps, by meaning, qd-08 (count): d-02, d-16, d-20, d-33, not d-02, d-16, d-20, d-27
- steps, by meaning, qd-10 (none): d-35, not nothing
- steps, by meaning, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- steps, by meaning, qf-08 (count): f-02, f-09, f-21, f-22, not f-02, f-09, f-21, f-22, f-34
- steps, by meaning, qf-11 (none): no answer (the steps are used up), not nothing
- steps, by meaning, qg-01 (find): nothing, not g-33
- steps, by meaning, qg-05 (find): g-08, g-19, not g-08, g-19, g-29
- steps, by meaning, qg-08 (count): g-05, g-14, g-26, not g-05, g-14, g-26, g-31
- steps, by meaning, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
