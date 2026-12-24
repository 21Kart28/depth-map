- date: 2026-12-24 10:58
- commit: 1bd4a92
- model: qwen3.5-4b
- prompts: ask v1 c92d348d

## Questions about earlier entries: held_out people, 48 questions

95% intervals in brackets.

| method | exactly right | F1 of the entries named | find | order | count | none |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.46 (0.31 to 0.60) | 0.75 (0.65 to 0.84) | 12 of 20 | 1 of 8 | 1 of 8 | 8 of 12 |
| one search, by words | 0.29 (0.17 to 0.42) | 0.54 (0.42 to 0.65) | 2 of 20 | 1 of 8 | 0 of 8 | 11 of 12 |
| one search, by meaning | 0.46 (0.31 to 0.60) | 0.72 (0.61 to 0.82) | 12 of 20 | 2 of 8 | 0 of 8 | 8 of 12 |
| steps, by meaning | 0.50 (0.35 to 0.65) | 0.73 (0.62 to 0.84) | 11 of 20 | 2 of 8 | 1 of 8 | 10 of 12 |

### everything: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 52 | 0 | 4 | 2.6 | 5.2 | 115201 | 2766 |

### one search, by words: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 51 | 0 | 3 | 2.1 | 4.0 | 24103 | 2300 |

### one search, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 50 | 0 | 2 | 2.3 | 3.9 | 23462 | 2463 |

### steps, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 47 | 0 | 0 | 3.3 | 5.1 | 69449 | 2939 |
| Step | 144 | 0 | 48 | 2.6 | 3.8 | 128085 | 5079 |

### Not exactly right

- everything, qd-04 (find): d-07, d-15, not d-07, d-23
- everything, qd-05 (find): d-09, not d-09, d-33
- everything, qd-06 (order): d-03, d-21, not d-03, d-13, d-21
- everything, qd-08 (count): d-02, d-16, d-20, not d-02, d-16, d-20, d-27
- everything, qd-09 (count): d-06, d-35, not d-06, d-30, d-35
- everything, qd-11 (none): no answer (the model gave no usable answer), not nothing
- everything, qe-01 (find): nothing, not e-08
- everything, qe-03 (find): nothing, not e-12
- everything, qe-04 (find): e-16, e-34, not e-34
- everything, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- everything, qe-07 (order): e-13, e-33, not e-13, e-21, e-33
- everything, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- everything, qe-10 (none): e-29, not nothing
- everything, qe-11 (none): no answer (the model gave no usable answer), not nothing
- everything, qf-04 (find): f-03, not f-03, f-30
- everything, qf-05 (find): f-17, not f-17, f-28
- everything, qf-06 (order): f-07, f-18, not f-07, f-18, f-33
- everything, qf-07 (order): f-08, f-31, not f-08, f-20, f-31
- everything, qf-08 (count): f-09, f-23, not f-02, f-09, f-21, f-22, f-34
- everything, qf-09 (count): no answer (the model gave no usable answer), not f-14, f-26
- everything, qg-05 (find): g-08, g-29, not g-08, g-19, g-29
- everything, qg-06 (order): g-01, g-09, g-34, not g-01, g-09, g-21, g-34
- everything, qg-07 (order): g-06, g-17, not g-06, g-17, g-32
- everything, qg-08 (count): g-05, g-26, not g-05, g-14, g-26, g-31
- everything, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
- everything, qg-11 (none): g-05, g-26, not nothing
- one search, by words, qd-01 (find): nothing, not d-10
- one search, by words, qd-02 (find): nothing, not d-31
- one search, by words, qd-03 (find): nothing, not d-28
- one search, by words, qd-04 (find): d-07, d-15, not d-07, d-23
- one search, by words, qd-05 (find): d-09, not d-09, d-33
- one search, by words, qd-06 (order): d-03, d-27, not d-03, d-13, d-21
- one search, by words, qd-08 (count): d-02, d-20, not d-02, d-16, d-20, d-27
- one search, by words, qd-09 (count): d-06, not d-06, d-30, d-35
- one search, by words, qd-11 (none): d-23, d-30, not nothing
- one search, by words, qe-01 (find): nothing, not e-08
- one search, by words, qe-02 (find): nothing, not e-26
- one search, by words, qe-03 (find): nothing, not e-12
- one search, by words, qe-04 (find): nothing, not e-34
- one search, by words, qe-05 (find): e-10, not e-10, e-24
- one search, by words, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- one search, by words, qe-07 (order): e-01, e-33, not e-13, e-21, e-33
- one search, by words, qe-08 (count): e-03, e-18, e-19, not e-03, e-18, e-25, e-36
- one search, by words, qe-09 (count): e-35, not e-09, e-35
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
- one search, by words, qg-06 (order): g-01, g-09, g-21, g-30, not g-01, g-09, g-21, g-34
- one search, by words, qg-07 (order): g-06, g-17, not g-06, g-17, g-32
- one search, by words, qg-08 (count): g-05, not g-05, g-14, g-26, g-31
- one search, by words, qg-09 (count): g-16, not g-02, g-16, g-28
- one search, by meaning, qd-01 (find): d-23, not d-10
- one search, by meaning, qd-04 (find): d-07, d-15, d-23, not d-07, d-23
- one search, by meaning, qd-06 (order): d-03, d-13, not d-03, d-13, d-21
- one search, by meaning, qd-08 (count): d-02, d-16, d-20, d-33, not d-02, d-16, d-20, d-27
- one search, by meaning, qd-09 (count): d-30, d-35, not d-06, d-30, d-35
- one search, by meaning, qd-11 (none): d-23, d-35, not nothing
- one search, by meaning, qe-03 (find): nothing, not e-12
- one search, by meaning, qe-05 (find): e-10, not e-10, e-24
- one search, by meaning, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- one search, by meaning, qe-07 (order): e-01, e-13, e-21, e-33, not e-13, e-21, e-33
- one search, by meaning, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- one search, by meaning, qe-09 (count): e-09, not e-09, e-35
- one search, by meaning, qe-10 (none): e-34, not nothing
- one search, by meaning, qe-11 (none): no answer (the model gave no usable answer), not nothing
- one search, by meaning, qf-02 (find): nothing, not f-12
- one search, by meaning, qf-05 (find): f-28, not f-17, f-28
- one search, by meaning, qf-07 (order): f-08, f-31, not f-08, f-20, f-31
- one search, by meaning, qf-08 (count): f-09, not f-02, f-09, f-21, f-22, f-34
- one search, by meaning, qf-09 (count): f-11, not f-14, f-26
- one search, by meaning, qf-11 (none): f-22, not nothing
- one search, by meaning, qg-01 (find): nothing, not g-33
- one search, by meaning, qg-05 (find): g-08, g-19, not g-08, g-19, g-29
- one search, by meaning, qg-06 (order): g-09, g-21, g-34, not g-01, g-09, g-21, g-34
- one search, by meaning, qg-07 (order): g-06, g-17, g-34, not g-06, g-17, g-32
- one search, by meaning, qg-08 (count): g-05, g-14, g-26, not g-05, g-14, g-26, g-31
- one search, by meaning, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
- steps, by meaning, qd-01 (find): nothing, not d-10
- steps, by meaning, qd-02 (find): d-02, d-31, not d-31
- steps, by meaning, qd-04 (find): d-07, d-15, d-23, not d-07, d-23
- steps, by meaning, qd-06 (order): d-03, d-13, not d-03, d-13, d-21
- steps, by meaning, qd-07 (order): d-02, d-20, d-27, not d-20, d-27
- steps, by meaning, qd-08 (count): nothing, not d-02, d-16, d-20, d-27
- steps, by meaning, qd-09 (count): d-06, d-08, d-19, d-26, d-30, d-35, not d-06, d-30, d-35
- steps, by meaning, qd-11 (none): d-23, not nothing
- steps, by meaning, qe-03 (find): nothing, not e-12
- steps, by meaning, qe-05 (find): e-10, not e-10, e-24
- steps, by meaning, qe-06 (order): e-07, e-27, not e-07, e-19, e-27
- steps, by meaning, qe-07 (order): e-01, e-13, not e-13, e-21, e-33
- steps, by meaning, qe-08 (count): e-03, e-18, e-36, not e-03, e-18, e-25, e-36
- steps, by meaning, qe-11 (none): e-01, e-13, e-21, e-33, not nothing
- steps, by meaning, qf-03 (find): nothing, not f-32
- steps, by meaning, qf-05 (find): f-28, not f-17, f-28
- steps, by meaning, qf-07 (order): f-08, f-31, not f-08, f-20, f-31
- steps, by meaning, qf-08 (count): nothing, not f-02, f-09, f-21, f-22, f-34
- steps, by meaning, qf-09 (count): nothing, not f-14, f-26
- steps, by meaning, qg-01 (find): nothing, not g-33
- steps, by meaning, qg-05 (find): g-08, g-19, not g-08, g-19, g-29
- steps, by meaning, qg-07 (order): g-06, g-17, g-32, g-34, not g-06, g-17, g-32
- steps, by meaning, qg-08 (count): g-05, g-14, g-26, not g-05, g-14, g-26, g-31
- steps, by meaning, qg-09 (count): g-02, g-16, not g-02, g-16, g-28
