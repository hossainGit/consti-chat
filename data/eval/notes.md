# Eval notes

Findings from experiments. `results.md` is rewritten by every run of
`scripts/eval.py`; this file keeps what was learned and decided.

## Milestone 3 (2026-12-08): 24 answerable questions, local bge-small embeddings

| Setup | hit@5 | MRR |
|---|---|---|
| vector only | 1.00 | 0.89 |
| keyword only (built-in, AND) | 0.12 | 0.12 |
| hybrid (built-in) | 1.00 | 0.89 |
| hybrid + bge query prefix | 1.00 | 0.91 |
| hybrid + named-article lookup (what /chat uses) | 1.00 | 0.92 |
| *experiment:* vector + OR keyword search | 1.00 | 0.83 |

- **The keyword half adds nothing measurable here.** langchain-postgres builds
  the full-text query with `plainto_tsquery`, which keeps only chunks that
  contain *every* word, so plain-English questions rarely match anything.
  Removing filler words ("say", "constitution") does not change that.
- **OR semantics is worse, not better.** Custom SQL matching *any* word lifted
  keyword-only hit@5 to 0.83, but fused with vector search MRR fell to 0.83:
  noisy keyword ranks push the right article down. Decision: keep the
  built-in hybrid search as specified.
- **bge query prefix:** +0.02 MRR is one question moving up one rank. Noise
  at this size; not adopted.
- **Named-article lookup** lifts MRR from 0.89 to 0.92.
- **Latency** (one request at a time; Neon in us-east-1, about 340 ms per
  round trip from here): vector search about 1.0 s, hybrid about 2.6 s. The
  library runs the vector query and then the keyword query, each on its own
  connection. A database region closer to the users would cut this most.
- **Answers** (gpt-6-luna, `--answers`): 24/24 cite an expected article,
  25/25 cite only retrieved sources, 25/25 carry the "not legal advice" line,
  and the off-topic question gets a plain refusal with no citations.

## Milestone 4 (2026-12-08): streaming latency

Where the time goes for one streamed answer (server log line `chat: ...`):

- The model is fast: first chunk 0.7-2.8 s after the prompt is sent, then
  about 100 chunks per second, so short answers arrive almost at once.
- The database link is the slow part: 270-1,200 ms per round trip to Neon in
  us-east-1 on a bad day, and 6 s to open a new connection.
- **Autocommit for reads** removed BEGIN/ROLLBACK round trips: hybrid search
  median 2.27 s -> 1.16 s (same pool, interleaved runs).
- **Warm-up search at startup** loads the embedding model and opens
  connections: the first request's retrieval went from 8.6-13 s to 1.6 s.
- Result: first token after 2.3-5.4 s (was 5.3-15.5 s). A database region
  closer to the users is the remaining big win.

## Milestone 6 (2026-12-08): final run

Run after uploads, `document_ids` filtering and the documents page were
added, with only the Constitution stored (test uploads deleted first).

- **Retrieval quality unchanged** from Milestone 3: hit@5 1.00 and MRR 0.92
  for the setup `/chat` uses. The same three questions miss first place
  (#12 and #17 at rank 2, #22 at rank 5).
- **Retrieval is faster**: the full setup averages 1.2 s per question (was
  2.3 s in Milestone 3), thanks to the autocommit reads from Milestone 4.
- **Answers unchanged in quality**: 24/24 cite an expected article, 25/25
  cite only retrieved sources and carry the disclaimer, the off-topic
  question is refused. Complete answers took 2.6-8.7 s (median 3.4 s).
- Three answers now cite one more article than in Milestone 3: #2 adds
  Art. 142 (also expected), #3 adds Art. 29 and #10 adds Art. 47. All were
  among the retrieved sources, so they count as valid.
