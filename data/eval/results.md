# ConstiChat eval results

Run 2026-12-08 16:43. 24 answerable questions (+1 unanswerable). Embeddings: local `BAAI/bge-small-en-v1.5` (384-d), table `chunks_local_384`.

## Retrieval (top 5, no model calls)

hit@5 = share of questions with an expected article in the top 5. MRR = mean of 1/rank of the first expected article.

| Setup | hit@5 | MRR | avg ms |
|---|---|---|---|
| vector | 1.00 | 0.89 | 808 |
| keyword | 0.12 | 0.12 | 1112 |
| hybrid-raw | 1.00 | 0.89 | 1263 |
| hybrid | 1.00 | 0.89 | 1335 |
| hybrid+prefix | 1.00 | 0.91 | 1264 |
| full | 1.00 | 0.92 | 1223 |

### Per question (setup: full)

| # | Kind | Question | Expected | Top 5 | Rank |
|---|---|---|---|---|---|
| 1 | paraphrase | What is the state religion of Bangladesh, and do other religions get equal status? | Art. 2A | **Art. 2A**, Art. 1, Preamble, Art. 28, Art. 9 | 1 |
| 2 | paraphrase | Can Parliament change the basic provisions of the Constitution? | Art. 7B, Art. 142 | **Art. 142**, **Art. 7B**, Art. 124, Art. 149, Art. 26 | 1 |
| 3 | paraphrase | Can the state treat a citizen differently because of their religion, caste or sex? | Art. 28 | **Art. 28**, Art. 2A, Art. 29, Art. 133, Art. 66 | 1 |
| 4 | paraphrase | Can the police keep someone locked up without telling them why they were arrested? | Art. 33 | **Art. 33**, Art. 35, Art. 47, Art. 135, Art. 32 | 1 |
| 5 | paraphrase | Within how many hours must an arrested person be taken to a magistrate? | Art. 33 | **Art. 33**, Art. 95, Art. 96, Art. 98, Art. 64 | 1 |
| 6 | paraphrase | Is forced labour allowed in Bangladesh? | Art. 34 | **Art. 34**, Art. 46, Art. 36, Preamble, Art. 1 | 1 |
| 7 | paraphrase | Can a person be prosecuted and punished twice for the same offence? | Art. 35 | **Art. 35**, Art. 7A, Art. 71, Art. 69, Art. 66 | 1 |
| 8 | paraphrase | Is freedom of the press guaranteed? | Art. 39 | **Art. 39**, Art. 47A, Art. 47, Art. 32, Art. 43 | 1 |
| 9 | named | What do Articles 27 and 29 guarantee? | Art. 27, Art. 29 | **Art. 27**, **Art. 29**, Art. 39, Art. 47A, Art. 141 | 1 |
| 10 | paraphrase | Can the government take away someone's land or property? | Art. 42 | **Art. 42**, Art. 143, Art. 135, Art. 47, Art. 99 | 1 |
| 11 | paraphrase | Is the privacy of letters and other private communication protected? | Art. 43 | **Art. 43**, Art. 39, Art. 78, Art. 51, Art. 125 | 1 |
| 12 | paraphrase | How can a citizen go to court if their fundamental rights are violated? | Art. 44, Art. 102 | Art. 27, **Art. 44**, Art. 36, Art. 40, Art. 47 | 2 |
| 13 | paraphrase | Who appoints the Chief Justice? | Art. 95 | **Art. 95**, Art. 97, Art. 94, Art. 113, Art. 100 | 1 |
| 14 | paraphrase | Until what age can a Supreme Court judge stay in office? | Art. 96 | **Art. 96**, Art. 98, Art. 99, Art. 95, Art. 97 | 1 |
| 15 | paraphrase | How many years does a President serve in one term? | Art. 50 | **Art. 50**, Art. 134, Art. 96, Art. 139, Art. 49 | 1 |
| 16 | paraphrase | Can the President pardon a convicted criminal or reduce a sentence? | Art. 49 | **Art. 49**, Art. 52, Art. 51, Art. 35, Art. 7A | 1 |
| 17 | paraphrase | How can Parliament remove the President for violating the Constitution or for misconduct? | Art. 52 | Art. 53, **Art. 52**, Art. 66, Art. 57, Art. 72 | 2 |
| 18 | paraphrase | Who commands the army, navy and air force? | Art. 61 | **Art. 61**, Art. 62, Art. 63, Art. 138, Art. 134 | 1 |
| 19 | paraphrase | What happens to an MP who votes in Parliament against the party that nominated them? | Art. 70 | **Art. 70**, Art. 66, Art. 71, Art. 73A | 1 |
| 20 | paraphrase | How old do you have to be to register as a voter? | Art. 122 | **Art. 122**, Art. 66, Art. 69, Art. 121 | 1 |
| 21 | paraphrase | Who appoints the Chief Election Commissioner? | Art. 118 | **Art. 118**, Art. 119, Art. 152, Art. 120, Art. 148 | 1 |
| 22 | paraphrase | Can the President make laws while Parliament is dissolved or not sitting? | Art. 93 | Art. 72, Art. 57, Art. 53, Art. 52, **Art. 93** | 5 |
| 23 | paraphrase | When can a state of emergency be declared, and which rights can be suspended during it? | Art. 141A, Art. 141B, Art. 141C | **Art. 141B**, **Art. 141C**, **Art. 141A**, Art. 49, Art. 47 | 1 |
| 24 | named | What does Art. 18A require the State to do? | Art. 18A | **Art. 18A**, Art. 23A, Art. 92A, Art. 141B, Art. 145A | 1 |
| 25 | unanswerable | What is the population of Dhaka today? | - | Art. 1, Art. 5, Art. 6, Art. 36, Preamble | - |

## Answers (`--answers`)

- Cites an expected article: 24/24
- All citations among the retrieved sources: 25/25
- Has the 'not legal advice' line: 25/25

| # | Cited | Cites expected | Citations valid | Disclaimer | Refusal ok | s |
|---|---|---|---|---|---|---|
| 1 | Art. 2A | yes | yes | yes | n/a | 3.0 |
| 2 | Art. 7B, Art. 142 | yes | yes | yes | n/a | 3.9 |
| 3 | Art. 28, Art. 29 | yes | yes | yes | n/a | 5.1 |
| 4 | Art. 33 | yes | yes | yes | n/a | 3.5 |
| 5 | Art. 33 | yes | yes | yes | n/a | 2.6 |
| 6 | Art. 34 | yes | yes | yes | n/a | 3.7 |
| 7 | Art. 35 | yes | yes | yes | n/a | 2.7 |
| 8 | Art. 39 | yes | yes | yes | n/a | 2.8 |
| 9 | Art. 27, Art. 29 | yes | yes | yes | n/a | 3.4 |
| 10 | Art. 42, Art. 47 | yes | yes | yes | n/a | 4.5 |
| 11 | Art. 43 | yes | yes | yes | n/a | 2.7 |
| 12 | Art. 44 | yes | yes | yes | n/a | 7.2 |
| 13 | Art. 95 | yes | yes | yes | n/a | 3.3 |
| 14 | Art. 96 | yes | yes | yes | n/a | 3.4 |
| 15 | Art. 50 | yes | yes | yes | n/a | 3.1 |
| 16 | Art. 49 | yes | yes | yes | n/a | 3.4 |
| 17 | Art. 52 | yes | yes | yes | n/a | 5.0 |
| 18 | Art. 61 | yes | yes | yes | n/a | 4.8 |
| 19 | Art. 70 | yes | yes | yes | n/a | 2.9 |
| 20 | Art. 122 | yes | yes | yes | n/a | 3.0 |
| 21 | Art. 118 | yes | yes | yes | n/a | 4.7 |
| 22 | Art. 93 | yes | yes | yes | n/a | 4.6 |
| 23 | Art. 141A, Art. 141C, Art. 141B | yes | yes | yes | n/a | 8.7 |
| 24 | Art. 18A | yes | yes | yes | n/a | 6.5 |
| 25 | - | n/a | yes | yes | yes | 3.0 |
