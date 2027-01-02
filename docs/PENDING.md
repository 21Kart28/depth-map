# What is not done

The gaps that matter most come first. `docs/EVALS.md` has the numbers behind them.

## Before anyone relies on it

- **No clinician has read any of it:** the fixed reply for danger (`safe_response.json`), the phrase lists, the 23 questions, the 29 themes. The crisis lines were checked against their sources on the dates in `crisis_resources.json` and need a new look before every release.
- **The check for danger has only been scored on made-up sentences.** Of 137 the phrase lists with Haiku behind them missed none. The lists alone, which is all there is without a key, miss 20 of 60 that say danger plainly and 30 of 32 that hint at it.
- **It still stops some ordinary answers,** 7 of 85 in the last test. The person gets the fixed reply with the crisis lines, and the answer has no themes.
- **On real posts the lists do no better than flagging everyone** (`eval/cssrs.py`, the Reddit C-SSRS dataset).
- **Entry text is not encrypted by the app.** The host of the database can read it, and so can whoever runs the site. Reads are not logged, and the privacy notice on the page has not been read by a lawyer.
- **Someone whose danger shows only between the lines can get an error instead of the fixed reply:** over a limit, over the month's budget, or when the model does not answer. Every error on an answer or a question has the crisis lines in it.
- **Feedback is not checked for danger.** The page shows 988 after it is sent.

## What the scores do not cover

- **The map leaves themes out.** For 10 made-up people it showed 19 of the 29 themes that should come back, all of them right. It was scored once, on people with 8 or 9 answers and no follow-ups.
- **Real people.** The test answers and labels come from this project, and no label has been checked by a second person.
- **Whether the replies are any good.** A program counts plain faults only. `eval/rate_replies.py` adds up what two people write in a sheet, and nobody has filled one in.
- **Replies to a follow-up question** were run for 8 answers, and only plain faults were counted. Replies with earlier answers in the prompt were not run.
- **3 answers over 14 days** is a guess at what "keeps coming back" means. With 2 answers the same Maps would show 33 of 37 themes, all right, but a rule picked on these people has to be scored on others. The limit of 2 follow-ups in a row is a guess too.

## Known faults

- Speech has only been tried with sound files played to the browser, not with a person at a microphone. It knows English only, and it gets words wrong, so the page asks to read the text before it is sent.
- With Haiku about 1 in 5 answers of `POST /ask` names the wrong entries, and nothing checks that its sentence is true. Past 40 entries it reads the 5 closest and does not say that there are more.
- The wording rules turn down a harmless reply now and then. "You have to be up at five" passes when the person wrote "I have to be up at five", and not when they wrote "I had to get up at five". The rules also miss advice in words they do not know.
- A passage on the map of a journal is the start of the answer, not the part about the theme.
- The analysis asks the model for four fields that the page does not show (`theme_confidence`, `candidate_themes`, valence and arousal). Taking them out changes the prompt, so it waits for the next scored run.
- With an embedder on, answers from before it have no vector and are not found.

## Therapists and clients

- **Only made-up people can use it.** For real accounts it is off behind `DEPTHMAP_SHARING`. No clinician has reviewed the brief, the map, the texts of the invitation, the rule for what a therapist sees, or the choice to show them nothing of a flagged answer.
- **It is not set up for client records.** There is no agreement with the companies that store or read the answers, and the texts about records, courts and a duty to report have not been read by a lawyer.
- **Nothing checks that a therapist's account belongs to a therapist.** Whoever has the code of an invitation can accept it. A code has 12 characters, works once and for 7 days.
- **Whoever writes to their therapist about danger is not heard.** A line that the check flags is not sent. The page says so before and after, and keeps saying it until the session. Whether that is right has to be decided by a clinician before real use, and so has the sentence "it did not write a reflection" in the fixed reply, which means nothing to a client, who never gets one.
- **What a client takes back stays on an open page for up to 10 seconds.** If the page cannot reach the server, nothing is removed. What someone has read, copied, printed or photographed stays with them.
- An answer with a shared and an unshared theme stays back whole, so a therapist can miss most of what a client wrote. The page says that there may be more, and never how much.
- A client can take a theme off an answer, and pick one of the 29 for an answer that has none. They cannot add a second one. They see what AI words for the therapist. It goes away when they take a theme off, and they cannot take it away alone.
- A client has no way yet to put a name to a theme, or to mark what helped. The made-up clients have such marks, and so has someone who had a journal before.
- With `DEPTHMAP_INVITE_CODE` set, the page has a box for that code only in the journal. A client's answers are then sorted by the keyword program.
- A client can have up to 10 therapists on the server. The page shows the newest one only. A new invitation from the same therapist takes the place of the older one.
- The log of views is deleted with the client's answers. It keeps a therapist's name as it was on that day, also after that therapist deletes the account. The page shows the newest 100 views, and the download has all of them.
- A therapist can open the same page many times, and each time is a line in the log: 300 in ten minutes from one address. A page that stays open is one line for 12 hours.
- Someone can type any name for other people to see, also "Dr." in front of it.
- **Sharing does not start with lookup by meaning on** (`DEPTHMAP_EMBEDDING_PROVIDER`). With earlier answers in the prompt, what is read out of a shared answer could repeat an unshared one. Answers that were analyzed while lookup was on are not treated differently.
- **The demo can be blocked for everyone.** At most 50 sets of made-up people exist at once, so 50 requests from a few addresses use them up for a day. The page still shows the demo then, from its own file, and cannot save anything in it.
- What a visitor types in the demo is read by the model and stays stored until someone opens the demo a day later. The page asks for no real information and cannot tell.

## Accounts and data

- A forgotten password cannot be reset, because no email address is asked for.
- Sign in with Google has only been tried against a made-up Google. Whether the real one gives an ID number for the `openid` scope alone is open, and `DEPLOY.md` says what to do if not.
- An account made with Google cannot get a password, so it cannot be disconnected from Google. It is never a therapist's: that takes a name and a password first, and Google can be added after.
- A guest who clears the browser's data leaves answers behind that nobody can open or delete. So do people from before there were accounts; `DEPLOY.md` has the SQL that removes those.
- The token is in local storage, where a script on the page could read it. A cookie would need the page and the API on one domain.
- Sign-ins share a limit of 100 in ten minutes, so someone with four addresses can hold them up for everyone.
- A flagged answer that is still with the model during `DELETE /me/answers`, or while the entry it follows up is deleted, is stored afterwards, because its reply says it is saved. Any other is refused.

## The server

- It sleeps after 15 idle minutes, and the next request waits up to a minute.
- Each storage call opens its own database connection: seven for one visit to the page. That is simple and lets Neon sleep, and it costs a handshake each time.
- `POST /guests` has no limit, because a limit there would stand between someone in danger and the crisis lines. Someone could fill the database with guests.
- The limit per address relies on `CF-Connecting-IP`, which Render does not document. If the header is missing, everyone shares one limit and the log says so once.
