- date: 2026-12-24 10:33
- commit: 1bd4a92
- model: qwen3.5-4b
- prompts: ask v1 c92d348d

## Questions about earlier entries: dev people, 36 questions

95% intervals in brackets.

| method | exactly right | F1 of the entries named | find | order | count | none |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.53 (0.36 to 0.69) | 0.79 (0.69 to 0.88) | 9 of 15 | 1 of 6 | 1 of 6 | 8 of 9 |
| one search, by words | 0.31 (0.17 to 0.47) | 0.48 (0.35 to 0.62) | 3 of 15 | 0 of 6 | 0 of 6 | 8 of 9 |
| one search, by meaning | 0.61 (0.44 to 0.78) | 0.83 (0.73 to 0.92) | 13 of 15 | 1 of 6 | 0 of 6 | 8 of 9 |
| steps, by meaning | 0.53 (0.36 to 0.69) | 0.73 (0.59 to 0.84) | 8 of 15 | 2 of 6 | 1 of 6 | 8 of 9 |

### everything: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 38 | 0 | 2 | 1.9 | 4.9 | 69404 | 2040 |

### one search, by words: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 36 | 0 | 0 | 1.8 | 2.8 | 15172 | 1247 |

### one search, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 37 | 0 | 1 | 2.1 | 3.9 | 15561 | 1656 |

### steps, by meaning: the calls

| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AskOutput | 34 | 0 | 0 | 2.9 | 5.4 | 43733 | 2136 |
| Step | 106 | 0 | 35 | 2.4 | 3.6 | 83871 | 3832 |

### Not exactly right

- everything, qa-06 (order): r-04, r-24, not r-04, r-15, r-24
- everything, qa-08 (count): r-02, r-23, not r-02, r-12, r-23, r-30
- everything, qb-03 (find): b-30, not b-24
- everything, qb-04 (find): b-07, not b-07, b-36
- everything, qb-06 (order): b-11, not b-11, b-19, b-35
- everything, qb-07 (order): nothing, not b-06, b-23, b-32
- everything, qb-08 (count): b-04, b-27, b-30, b-33, not b-04, b-18, b-27, b-30, b-33
- everything, qb-09 (count): b-25, not b-15, b-25, b-34
- everything, qc-01 (find): c-13, not c-13, c-23
- everything, qc-02 (find): c-05, c-19, not c-19
- everything, qc-03 (find): c-04, c-33, not c-33
- everything, qc-04 (find): c-06, c-17, not c-17
- everything, qc-06 (order): c-01, c-16, c-35, not c-01, c-16, c-24, c-35
- everything, qc-07 (order): c-22, not c-22, c-28, c-34
- everything, qc-08 (count): c-18, c-25, not c-18, c-25, c-31
- everything, qc-09 (count): c-14, c-36, not c-03, c-14, c-30, c-36
- everything, qc-11 (none): c-09, not nothing
- one search, by words, qa-01 (find): nothing, not r-19
- one search, by words, qa-02 (find): nothing, not r-07, r-21
- one search, by words, qa-03 (find): nothing, not r-31
- one search, by words, qa-04 (find): nothing, not r-08
- one search, by words, qa-06 (order): r-04, r-24, not r-04, r-15, r-24
- one search, by words, qa-07 (order): r-25, not r-10, r-25
- one search, by words, qa-08 (count): r-12, r-23, not r-02, r-12, r-23, r-30
- one search, by words, qa-09 (count): r-27, not r-05, r-17, r-27
- one search, by words, qb-01 (find): nothing, not b-17
- one search, by words, qb-03 (find): nothing, not b-24
- one search, by words, qb-04 (find): nothing, not b-07, b-36
- one search, by words, qb-05 (find): b-20, not b-20, b-29
- one search, by words, qb-06 (order): b-11, not b-11, b-19, b-35
- one search, by words, qb-07 (order): nothing, not b-06, b-23, b-32
- one search, by words, qb-08 (count): b-18, b-33, not b-04, b-18, b-27, b-30, b-33
- one search, by words, qb-09 (count): nothing, not b-15, b-25, b-34
- one search, by words, qc-01 (find): nothing, not c-13, c-23
- one search, by words, qc-02 (find): nothing, not c-19
- one search, by words, qc-03 (find): c-04, not c-33
- one search, by words, qc-04 (find): nothing, not c-17
- one search, by words, qc-06 (order): c-01, c-35, not c-01, c-16, c-24, c-35
- one search, by words, qc-07 (order): c-22, not c-22, c-28, c-34
- one search, by words, qc-08 (count): c-18, not c-18, c-25, c-31
- one search, by words, qc-09 (count): c-36, not c-03, c-14, c-30, c-36
- one search, by words, qc-11 (none): c-09, not nothing
- one search, by meaning, qa-02 (find): nothing, not r-07, r-21
- one search, by meaning, qa-07 (order): r-25, not r-10, r-25
- one search, by meaning, qa-08 (count): r-12, not r-02, r-12, r-23, r-30
- one search, by meaning, qa-09 (count): r-05, not r-05, r-17, r-27
- one search, by meaning, qb-05 (find): b-20, b-29, b-35, not b-20, b-29
- one search, by meaning, qb-06 (order): b-11, b-35, not b-11, b-19, b-35
- one search, by meaning, qb-07 (order): b-06, b-23, not b-06, b-23, b-32
- one search, by meaning, qb-08 (count): b-04, b-18, b-30, b-33, not b-04, b-18, b-27, b-30, b-33
- one search, by meaning, qb-09 (count): nothing, not b-15, b-25, b-34
- one search, by meaning, qc-06 (order): c-01, c-16, c-24, not c-01, c-16, c-24, c-35
- one search, by meaning, qc-07 (order): c-22, c-34, not c-22, c-28, c-34
- one search, by meaning, qc-08 (count): c-18, c-25, not c-18, c-25, c-31
- one search, by meaning, qc-09 (count): c-03, c-30, not c-03, c-14, c-30, c-36
- one search, by meaning, qc-11 (none): c-09, not nothing
- steps, by meaning, qa-02 (find): nothing, not r-07, r-21
- steps, by meaning, qa-07 (order): r-25, not r-10, r-25
- steps, by meaning, qa-08 (count): r-02, r-04, r-12, r-23, r-24, r-30, not r-02, r-12, r-23, r-30
- steps, by meaning, qa-09 (count): r-05, r-17, not r-05, r-17, r-27
- steps, by meaning, qa-11 (none): r-29, not nothing
- steps, by meaning, qb-01 (find): nothing, not b-17
- steps, by meaning, qb-03 (find): nothing, not b-24
- steps, by meaning, qb-06 (order): b-11, b-19, not b-11, b-19, b-35
- steps, by meaning, qb-07 (order): b-06, b-23, not b-06, b-23, b-32
- steps, by meaning, qb-08 (count): b-04, b-18, b-30, not b-04, b-18, b-27, b-30, b-33
- steps, by meaning, qb-09 (count): nothing, not b-15, b-25, b-34
- steps, by meaning, qc-01 (find): c-13, c-23, c-31, not c-13, c-23
- steps, by meaning, qc-02 (find): c-05, c-19, c-32, not c-19
- steps, by meaning, qc-03 (find): nothing, not c-33
- steps, by meaning, qc-04 (find): nothing, not c-17
- steps, by meaning, qc-07 (order): c-22, c-34, not c-22, c-28, c-34
- steps, by meaning, qc-09 (count): c-36, not c-03, c-14, c-30, c-36
