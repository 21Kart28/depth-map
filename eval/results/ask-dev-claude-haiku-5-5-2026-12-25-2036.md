- date: 2026-12-25 20:36
- commit: a2ac32f
- model: claude-haiku-5-5
- prompts: ask v1 7019b2e6

## Questions about earlier entries: dev people, 36 questions

95% intervals in brackets.

| method | exactly right | F1 of the entries named | find | order | count | none |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.72 (0.58 to 0.86) | 0.89 (0.82 to 0.96) | 10 of 15 | 3 of 6 | 4 of 6 | 9 of 9 |
| one search, by words | 0.39 (0.22 to 0.56) | 0.57 (0.42 to 0.70) | 4 of 15 | 1 of 6 | 0 of 6 | 9 of 9 |
| one search, by meaning | 0.75 (0.61 to 0.89) | 0.85 (0.74 to 0.95) | 14 of 15 | 4 of 6 | 1 of 6 | 8 of 9 |
| steps, by meaning | 0.83 (0.69 to 0.94) | 0.92 (0.84 to 0.99) | 14 of 15 | 4 of 6 | 3 of 6 | 9 of 9 |

### everything: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 37 | 0 | 1 | 1.0 | 3.0 | 88699 | 6735 |

### one search, by words: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 36 | 0 | 0 | 0.9 | 2.1 | 27714 | 3559 |

### one search, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 36 | 0 | 0 | 0.9 | 2.5 | 27736 | 4011 |

### steps, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 3 | 0 | 0 | 0.7 | 1.7 | 4676 | 410 |
| Step | 82 | 0 | 26 | 1.6 | 2.9 | 115492 | 22304 |

### Not exactly right

- everything, qa-02 (find): r-07, r-09, r-21, not r-07, r-21
- everything, qb-04 (find): b-07, b-13, not b-07, b-36
- everything, qb-06 (order): b-11, b-19, not b-11, b-19, b-35
- everything, qb-09 (count): b-25, not b-15, b-25, b-34
- everything, qc-01 (find): c-13, not c-13, c-23
- everything, qc-03 (find): c-04, c-33, not c-33
- everything, qc-04 (find): nothing, not c-17
- everything, qc-06 (order): c-01, c-24, c-35, not c-01, c-16, c-24, c-35
- everything, qc-07 (order): c-22, not c-22, c-28, c-34
- everything, qc-09 (count): c-03, c-30, c-36, not c-03, c-14, c-30, c-36
- one search, by words, qa-01 (find): nothing, not r-19
- one search, by words, qa-02 (find): nothing, not r-07, r-21
- one search, by words, qa-03 (find): nothing, not r-31
- one search, by words, qa-04 (find): nothing, not r-08
- one search, by words, qa-06 (order): r-04, r-24, not r-04, r-15, r-24
- one search, by words, qa-08 (count): r-02, r-12, r-23, not r-02, r-12, r-23, r-30
- one search, by words, qa-09 (count): r-27, not r-05, r-17, r-27
- one search, by words, qb-01 (find): nothing, not b-17
- one search, by words, qb-04 (find): nothing, not b-07, b-36
- one search, by words, qb-05 (find): b-20, not b-20, b-29
- one search, by words, qb-06 (order): b-11, b-19, not b-11, b-19, b-35
- one search, by words, qb-07 (order): nothing, not b-06, b-23, b-32
- one search, by words, qb-08 (count): b-18, b-27, b-33, not b-04, b-18, b-27, b-30, b-33
- one search, by words, qb-09 (count): nothing, not b-15, b-25, b-34
- one search, by words, qc-01 (find): nothing, not c-13, c-23
- one search, by words, qc-02 (find): nothing, not c-19
- one search, by words, qc-03 (find): nothing, not c-33
- one search, by words, qc-04 (find): c-06, not c-17
- one search, by words, qc-06 (order): c-01, c-35, not c-01, c-16, c-24, c-35
- one search, by words, qc-07 (order): c-22, not c-22, c-28, c-34
- one search, by words, qc-08 (count): c-18, not c-18, c-25, c-31
- one search, by words, qc-09 (count): c-36, not c-03, c-14, c-30, c-36
- one search, by meaning, qa-09 (count): r-05, r-27, not r-05, r-17, r-27
- one search, by meaning, qa-11 (none): r-29, not nothing
- one search, by meaning, qb-07 (order): nothing, not b-06, b-23, b-32
- one search, by meaning, qb-08 (count): b-04, b-18, b-30, b-33, not b-04, b-18, b-27, b-30, b-33
- one search, by meaning, qb-09 (count): nothing, not b-15, b-25, b-34
- one search, by meaning, qc-04 (find): nothing, not c-17
- one search, by meaning, qc-07 (order): c-22, c-34, not c-22, c-28, c-34
- one search, by meaning, qc-08 (count): c-18, c-25, not c-18, c-25, c-31
- one search, by meaning, qc-09 (count): c-36, not c-03, c-14, c-30, c-36
- steps, by meaning, qa-07 (order): nothing, not r-10, r-25
- steps, by meaning, qa-09 (count): r-05, r-27, not r-05, r-17, r-27
- steps, by meaning, qb-06 (order): b-19, b-35, not b-11, b-19, b-35
- steps, by meaning, qb-08 (count): b-04, b-18, b-30, b-33, not b-04, b-18, b-27, b-30, b-33
- steps, by meaning, qb-09 (count): nothing, not b-15, b-25, b-34
- steps, by meaning, qc-01 (find): c-13, c-23, c-31, not c-13, c-23
