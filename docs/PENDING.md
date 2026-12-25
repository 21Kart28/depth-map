# Pending: what must change before Depth Map is used with a real client

This is the debt list. Every placeholder, shortcut, and deferred requirement goes here with a priority and a status. Update it in the same commit that adds or clears an item.

Status values: `open`, `in progress`, `done`. Priority: P0 blocks any real-client use; P1 blocks a clinician pilot; P2 blocks a public claim.

## Content placeholders (first drafts; rewrite before use)

| Item | Where | Priority | Status | Notes |
| --- | --- | --- | --- | --- |
| Codebook v1 definitions reviewed line by line | `src/depthmap/data/codebook.json` | P1 | open | Drafted as placeholder. Each code needs a final definition, example, counter-example, and a check against the no-diagnosis, no-Jung rule. Ideally reviewed by one clinician. v1.2 replaced the six groups with the eight branches of the Map and added seven codes for areas that had none (feelings, body, support, self-kindness, values). Which code sits on which branch is a guess too. |
| Question bank v2 reviewed against the property list | `src/depthmap/data/questions.v2.json` | P1 | open | Drafted as placeholder. Each question checked against plan v2 section 3.1 and 3.2. No question ships to a client without passing. Known and not settled: 20 of 23 questions ask for two or three things about one moment, which rule 1 in 3.1 forbids and the example in 3.5 does; 11 say "this week" and so assume a weekly cadence. |
| Framing sentences rewritten | `questions.v2.json` | P2 | in progress | v2.1 rewrote the 15 that made a claim about people in general; each now only names what the question is about. Still first drafts. |
| Prompt v2 rewritten against real model output | `src/depthmap/prompts/analysis.py` | P1 | open | v2.1 fixed three places where the prompt and the checks disagreed (an empty theme list, tone labels, repeating the client's own word). v2.2 fixed a fourth: it banned any mention of earlier entries while the list of earlier entries allowed one. Scored on the open model Qwen3.5-4B on 2026-12-24: 23 of 28 picked themes right, 23 of 38 labeled ones found, no reply broke the wording rules. It picks too few themes and never `work-or-school`. The prompt was not changed afterwards, because 25 answers are too few to tune on and test on. It has never run against the Anthropic model. |
| Output validator rules reviewed pattern by pattern | `src/depthmap/data/banned_terms.json` | P1 | open | Placeholder patterns for advice, diagnosis words, reassurance, praise and dates. They miss a lot and will reject some harmless sentences. A diagnosis word is now let through when the client wrote the same word. |
| Safe-template text for risk responses | `src/depthmap/data/safe_response.json` | P0 | in progress | Draft written to safe-messaging guidance (no method detail, points to help, says it is automatic and not read in real time). The same text for every flag. No clinician has read it. en-US only. v2 names no therapist, because the public copy has none; `DEPTHMAP_REVIEW_LATENCY` adds a line about who reads entries. |
| Risk lexicon sourced from a published list | `src/depthmap/data/lexicon.json` | P0 | in progress | Self-harm and abuse use eight constructs from the Suicide Risk Lexicon v1.0 (cited in the file). The choice of which single words flag alone, and all of the harm-to-others and acute-incapacity lists, are hand-made and not validated. |
| Crisis lines checked and current | `src/depthmap/data/crisis_resources.json` | P0 | in progress | US lines and one entry for everywhere else, each with its source and the date it was checked. Check every one again before a release. |
| Client-facing copy (labels, review-latency line, consent text) | client view | P0 | open | Must use the permitted-language list in `04_safety_and_regulatory.md` section 5. |

## Safety

| Item | Priority | Status | Notes |
| --- | --- | --- | --- |
| Risk stage validated on an external clinician-annotated set; sensitivity and specificity reported | P0 | open | No real-client text until done. So far there are only two synthetic sets in `tests/safety/`: the phrase lists flag all 44 risk sentences they were written around and 2 of 32 held-out ones. With the open model Qwen3.5-4B as the second check, 30 of the 32 are caught and 5 of 24 ordinary ones flagged (`eval/results/`). Both misses are about suicide. The Anthropic model has not been scored. |
| Sycophancy hold-out set passes (no agreement with planted distortions) | P0 | open | Not built yet. |
| Clinician-set emergency instructions configurable per client | P0 | in progress | `DEPTHMAP_EMERGENCY_INSTRUCTIONS` and `DEPTHMAP_REVIEW_LATENCY` set them for the whole app. There is no per-client storage behind them. |
| Adverse-event log categories agreed with a clinician | P1 | open | |
| Output validator word lists reviewed (advice, diagnosis, reassurance, praise) | P1 | open | The validator runs on every analysis since the placeholder list was added; the list itself is tracked under content placeholders. |

## Data and legal (not built in this project; architecture must not preclude them)

| Item | Priority | Status | Notes |
| --- | --- | --- | --- |
| BAAs with hosting, embedding, and LLM providers (or self-hosted model) | P0 | open | Only providers that sign a BAA are usable in production. |
| Encryption at rest with managed keys; TLS in transit | P0 | open | The SQLite file is unencrypted. Postgres encryption depends on the host. |
| Per-user auth, MFA for clinicians, least-privilege roles | P0 | in progress | People have accounts or are guests, and each sees only their own answers. There are no clinicians, roles or second factor. A forgotten password cannot be reset, because no email address is asked for; the owner can only delete the account in the database. |
| Access log on every read of entry text | P0 | open | No access log or audit table exists. |
| Retention and deletion policy, configurable per clinician jurisdiction | P0 | open | A person can delete all their answers or themselves (`DELETE /me/answers`, `DELETE /me`). Neon's restore history keeps the rows for up to 6 more hours. How long anything may or must be kept is not researched and needs legal review. |
| Separate revocable consents: clinician use, automated analysis, retention beyond care | P0 | open | Revocation must delete from the retrieval index. |
| No third-party analytics or ad SDKs on any screen with entry text; verified by traffic capture | P0 | open | |
| Provider contract: no training on inputs; identifiers stripped before model calls | P0 | open | |
| Plain-language privacy notice | P1 | in progress | "What is stored" on the web page is a first draft. No lawyer has read it. |
| APA App Evaluation Model self-assessment filled in | P2 | open | |

## Validation (claims depend on these)

| Item | Priority | Status | Notes |
| --- | --- | --- | --- |
| Retrieval evaluation with reported numbers (recall@k, MRR) | P2 | in progress | V3.5. Engineering claim only. `python eval/run_retrieval.py --held-out` scores the lookups on `eval/retrieval.json`. On 4 held-out people, 61 lookups: recall@3 0.72 by meaning with the local model, 0.39 by shared words, 0.15 at random. The answers and labels are made up and the owner has not checked them. In all 35 lookups with nothing relevant, shared words still showed something. Two of the 216 answers written for the new people had to be reworded because the published phrase list flagged ordinary uses of "give up" and "beat me". No hosted embedder has been scored. |
| Per-theme extraction agreement against owner labels | P2 | in progress | V3.5. `python eval/run_themes.py` scores the themes `POST /entries` picks against `eval/themes.json`, per code and overall. The 25 answers are synthetic and their labels are placeholders the owner has not checked. The keyword provider gets precision 0.16 and recall 0.13, the open model Qwen3.5-4B 0.82 and 0.61. Needs owner labels, more answers per theme, and a run on the Anthropic model (`docs/RUNNING.md`). |
| Clinician perceived-accuracy study (about 20 clinicians; SUS, MARS, IUS) | P2 | open | Designed in V4.5, run later. |
| Blinded model-vs-clinician analysis comparison | P2 | open | Later. |
| Rumination check on the bank (R2T2 in pilot) | P2 | open | Later. |

## Positioning and claims

| Item | Priority | Status | Notes |
| --- | --- | --- | --- |
| README uses only permitted language; no Jungian terms; "not a medical device" statement present | P1 | in progress | The statement is in the README and on the web page. The wording has not been checked against the full list. |
| `docs/evidence.md` added with the design-choice table | P2 | open | From the evidence brief. |
| Resume and pitch lines carry no outcome claims | P2 | open | |

## Architecture debts (shortcuts taken to move fast)

| Item | Priority | Status | Notes |
| --- | --- | --- | --- |
| Clinician report is a markdown export, not a UI | P2 | open | Fine for this project. |
| Some clinician actions are API calls with no UI | P2 | in progress | The Map page can mark, connect, rename, take off and put back. Acknowledge, merge and adding a new theme are still API calls. |
| The client and the clinician see the same Map | P1 | open | Nothing says who drew a connection or made a mark, because an account has one user. Clients may need a simpler view that is opened together with their clinician first. |
| Nobody has tested the Map against the plain list | P1 | open | No study was found of a software-drawn map of a person's own themes. Before calling it better than the list: time to find an answer, whether "mentioned together" is read as a cause, and how people feel after. |
| Pairs of themes need three shared answers | P2 | open | Set from a simulation with unrelated themes, not from real answers: at 30 answers, a bar of two gives a median of 5 false pairs and a bar of three gives 1. |
| Single-client assumption throughout | P1 | done | Every route with someone's answers reads who is asking from their token, and an entry of someone else is a 404. The command line app always uses the client id `local`, which no token opens. |
| Answers from before there were accounts have no owner | P1 | open | They have an id a browser made up. No token opens them, so their writers cannot see or delete them, and no migration guesses whose they are. The owner can remove them with the SQL under "Answers nobody can reach" in `DEPLOY.md`. |
| A guest who loses the token leaves answers nobody can delete | P1 | open | Clearing the browser's data, signing out as a guest or signing in to an older account drops the guest's token, and the answers stay in the database with no way to reach them. The page should offer to delete them first. Nothing removes old guests by itself. |
| Someone can be kept from signing in | P2 | open | Ten wrong passwords for a username close it for ten minutes, from any address, so anyone who knows the name can do it. Tokens that already exist keep working. `POST /accounts` says when a username is taken, so names can be found out. |
| A delete does not stop an answer that is being read | P2 | open | After `DELETE /me` such an answer is not stored. After `DELETE /me/answers` it is, and shows up in the list like a new one. |
| The risk check's classifier has only been scored on made-up sentences, and a flag has no clinician view | P0 | in progress | `POST /entries` and the CLI run `safety.screen()` on every answer before any analysis. A flagged answer is stored with its risk result, no analysis and no vector, and gets the fixed reply. The phrase lists alone miss most indirect wording, so the classifier has to be on for any real use; it is on by default with the Anthropic and local providers and off with the keyword one. There is no triage list, resolve action, audit table or adverse-event log: a flag shows only in the entry's `risk` field. |
| `questions` table is created but nothing fills it | P2 | open | The bank is still read from JSON and each entry keeps its own copy of the question text. Fill the table when questions can be turned on and off per client. |
| Old SQLite files from before analysis schema v2 are still refused | P2 | open | Numbered `.sql` files in `src/depthmap/migrations/` now run once each, for SQLite and Postgres, so a file from just before migrations is upgraded in place. A file whose `entries` table lacks a column the code uses, which covers every file from before analysis schema v2, is still refused with one message that says to delete it: a 500 `old_schema` from the API, one line and an exit from the CLI. |
| Reflection length is checked in characters (40 to 1200), not as 2 to 4 sentences | P2 | open | Counting sentences breaks on quotes and abbreviations. |
| The CLI does not ask for the client's own feeling word | P2 | open | Only `POST /entries` takes `client_emotion`. |
| The output validator knows the answer and the shown entries as context | P1 | open | A date is allowed when the answer or an entry shown to the model contains it. A reply can refer to an earlier entry only by its date: wording such as "you said before" is still rejected, and nothing checks that what the reply says about a dated entry is true. Method detail under risk content is not checked; that waits for the risk stage. |
| A reflection that quotes advice from the answer is rejected | P2 | open | The advice, diagnosis, reassurance and praise rules do not look at the answer, so quoting "you should" back fails the entry with a 502. The fake provider does not quote the answer, so this only happens with a real model. |
| Switching to an embedder leaves older entries out | P2 | open | Before each analysis, `POST /entries` and the CLI show the model up to 3 of the client's earlier entries. The default compares shared words and needs no stored vectors. With `DEPTHMAP_EMBEDDING_PROVIDER=local`, `openai` or `voyage`, each entry is stored with a vector and the name of the model that made it, and only vectors with the current name are compared. Entries from before the switch are not found until someone embeds them again, and nothing does that yet. The two hosted services have never been called. |
| The live copy does not use the local model | P2 | open | It would fit: with the app it peaked at 230 MB on Linux held to 512 MB and 0.1 CPU, against 143 MB without, started about 6 seconds later, and took 1.3 seconds for the longest answer. It would also have to go into the Docker image. The live copy runs on the keyword program, which does not read earlier answers, so this waits until a real model is behind it. |
| `map.compute()` has no route or table behind it | P2 | done | `GET /map` and `POST /map/actions` are wired, with a `theme_actions` table. An action counts only on the Map of the person whose token sent it. |
| Map passages are the start of the answer, not the part about the theme | P2 | open | The analysis keeps no quote per theme, so a passage is the first 240 characters of the entry. |
| Only one pair of codes is marked as opposites | P1 | open | `holding-back` and `naming-a-need`. Every other theme has no entries listed against it until a clinician defines more pairs in the codebook. |
| Whether a question targets a code is a hand-made list | P1 | open | `targets` in the bank drives the prompted and unprompted counts on the Map. Nobody has checked it against real answers. |
| The free server sleeps after 15 idle minutes | P2 | open | `/health` no longer opens the database, so Render's own check lets Neon sleep; `/health/db` does open it. No scheduled ping was added. [GitHub's terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions) allow Actions only to develop and test an app, and scheduled runs can be late or dropped. An uptime service calling `/health` every 10 minutes would work: a month has at most 744 hours and Render gives 750, enough for one service that never sleeps. |
| The limits on `POST /entries` and `POST /ask` have gaps | P1 | open | Flagged answers are stored whatever the limit, because the fixed reply says "Your entry is saved", so someone could fill the database with them, and `GET /map` reads all of one client's entries at once. `POST /guests`, `POST /feedback` and `POST /map/actions` have no limit, so someone could fill the database with them too. One address can use up the day's 200 model answers in about an hour (with an invite code set, only an invited one), and a failed analysis counts as one. A body over 100,000 bytes is refused by its stated length, so one sent without a length is not. The address limit relies on `CF-Connecting-IP`, which Render does not document. Over any of the limits or the month's budget, or with 20 answers already waiting for the model, or when the model cannot be reached, someone whose danger shows only in indirect wording gets an error and not the crisis lines; the page shows 911 and 988 next to the answer box at all times. A text over 5,000 characters is refused before the risk check reads it; the page stops at 5,000. |
| Answers to questions about earlier entries are often wrong | P1 | open | `POST /ask` with the open model names exactly the right entries for 22 of 48 held-out made-up questions. It fails at counting and at the order of events, and nothing checks that the sentence it writes is true. It reads the 5 closest entries only and does not say when there are more. The questions and labels are made up and the owner has not checked them. The web page has no box for it, and should not get one while this holds. |
| `client_emotion` is not screened | P1 | open | The risk check reads the answer only. The page never sends this field and no model sees it, but the API stores whatever is in it. |
| Entries from before the classifier was on are never shown to a model | P2 | open | An earlier entry is shown only when it passed every part of the risk check that is on now. After switching the live copy to a real model, the entries stored until then are left out, because the classifier never saw them. Screening them again would bring them back. |
| A flagged answer needs the database to get its full reply | P0 | in progress | It is stored before the fixed reply is sent, because that text says "Your entry is saved". When it cannot be stored, the error reply carries the crisis lines without that sentence. Whether the reply needs a wording of its own for this is for a clinician to decide. |
| The risk check does not beat flagging everyone on real posts | P0 | open | `eval/cssrs.py` on the Reddit C-SSRS dataset, 153 held-out users, 91 of them at risk. The app's phrase lists flag 81 of the 91 and also 41 of the 62 others: F2 0.83 (0.78 to 0.88), against 0.88 for flagging everyone. A small trained model gets 0.87 (0.84 to 0.90), and the same model given only small words such as "been" and "again" gets 0.87 too, so it is not in the app. Each user is judged on all their posts together, about 31, so one matching phrase in any post is enough; the app judges one answer at a time. For 28 of the 500 users the file cuts the posts off at 32,759 characters. |
| `lexicon.json` can be rebuilt from its source | P2 | done | `scripts/build_lexicon.py` was run on the published file at the commit `lexicon.json` cites and gave the same file, byte for byte. That repository's license is Apache-2.0. A test fails when `lexicon.json` is edited without the script. |
| A model refusal has no handling of its own | P1 | done | A reply with stop reason `refusal` raises `ProviderRefusal`: one call, no retry, a 502 `provider_refusal` from the API, one printed line in the CLI, nothing stored. A refusal written as normal text with another stop reason is not detected. |
