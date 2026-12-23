# ConstiChat

![Python 3.12](https://img.shields.io/badge/Python-3.12-1f2a4d)
![FastAPI](https://img.shields.io/badge/FastAPI-LangChain-2f7d6b)
![Next.js 16](https://img.shields.io/badge/Next.js-16-1a2033)
![Postgres with pgvector](https://img.shields.io/badge/Postgres-pgvector-2f6fb0)

Ask questions about the Constitution of the People's Republic of Bangladesh in
plain English. ConstiChat finds the relevant articles, streams an answer that
cites them (`[Art. 27]`), and lets you open any cited article to read its full
text. You can also add your own PDF, Markdown or text files and ask about them
alongside the Constitution.

It is a learning project for retrieval-augmented generation (RAG): a small,
commented codebase. The backend uses FastAPI and LangChain, with Postgres
(pgvector) for search, and the frontend uses Next.js.

Answers come only from the stored documents. They can still be wrong, and
they are not legal advice.

![An answer about arrest and detention, with a stitched thread from its citation to Article 33 in the margin](docs/images/answer.png)

| Start with a question | Read the cited article in full |
|---|---|
| ![The home page with six example questions](docs/images/home.png) | ![Article 33 open beside the answer, in the night theme](docs/images/article-night.png) |

The design borrows from *nakshi kantha*, the embroidered quilts of Bengal.
Each Part of the Constitution has its own thread colour, and the stitches
beside a searched article show how closely it matched the question.

**Contents:** [How it works](#how-it-works) · [Setup](#setup) ·
[Deploy to Vercel](#deploy-to-vercel) · [Commands](#commands) · [API](#api) · [Tests](#tests) ·
[Eval results](#eval-results) · [Security](#security) ·
[Known limitations](#known-limitations)

## How it works

```mermaid
flowchart LR
    UI["Next.js app<br/>Chat and Documents pages"]

    subgraph API["FastAPI backend"]
        Chat["POST /chat<br/>streams the answer"]
        Docs["/documents<br/>upload, list, delete"]
        Ingest["Ingestion<br/>parse, chunk, embed"]
        Embed["FastEmbed<br/>bge-small on the CPU"]
    end

    DB[("Neon Postgres<br/>pgvector and full-text search")]
    LLM["Experiential Labs gateway<br/>gpt-6-luna"]

    UI -- question --> Chat
    UI -- files --> Docs
    Docs --> Ingest
    Ingest --> Embed
    Ingest -- passages and vectors --> DB
    Chat -- hybrid search --> DB
    Chat -- question and sources --> LLM
    LLM -- answer tokens --> Chat
    Chat -- tokens, then sources --> UI
```

**Ingestion** (`make ingest`, or an upload):

1. The Constitution's HTML page is parsed into its 150+ articles. Each one
   keeps its number, marginal heading, Part, Chapter and amendment notes.
   Uploaded PDFs are read page by page with pypdf; Markdown and text files
   are read as they are.
2. Each article becomes one passage. Long articles and uploaded files are
   split into passages of about 400 tokens, with 60 tokens of overlap.
3. FastEmbed turns each passage into a 384-number vector with the
   `BAAI/bge-small-en-v1.5` model. The model runs locally on the CPU, for
   free. Passages and vectors go into Postgres. A passage that has not
   changed is skipped, so running ingestion again is cheap.

**Answering a question** (`POST /chat`):

1. A follow-up question ("and who appoints them?") is first rewritten into
   a standalone question, using the last few messages.
2. Retrieval combines two methods:
   - Articles named in the question ("Article 27") are fetched directly.
   - Hybrid search runs vector similarity and Postgres full-text search
     (top 8 each) and merges the two lists with reciprocal rank fusion. The
     best 5 passages are kept.
3. The model gets those passages with strict rules: answer only from them,
   cite every claim with its label, say plainly when the text doesn't answer
   the question, and end with a "not legal advice" line.
4. The answer streams back as Server-Sent Events: `token` events, then
   `sources`, then `done`. Every answer is saved to the `chat_logs` table.

Repeated first questions come from an in-memory cache for an hour, and each
client may ask 5 questions a minute.

```
backend/
  app/
    main.py          app startup: migrations, embedding model, routes
    config.py        settings from backend/.env and ~/.explabs.env
    db.py            engines, migrations, vector table, hybrid search config
    ingest/          Constitution parser, file loaders, chunker, pipeline
    rag/             retrieval, prompts, the chain (condense, retrieve, answer)
    routes/          /chat, /articles, /documents, /ingest, /health
  migrations/        SQL files, applied in order at startup
  tests/             pytest
frontend/src/
  app/               pages: / (chat) and /documents
  components/        chat, documents, shared UI (shadcn/ui)
  lib/               API client, SSE stream reader, citation helpers
scripts/             ingest.py, eval.py, list_models.py
data/
  raw/               the Constitution (English HTML)
  uploads/           files added on the Documents page (git-ignored)
  eval/              eval questions, latest results, notes
```

## Setup

```
git clone https://github.com/hossainGit/consti-chat.git
cd consti-chat
```

You need:

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer
- GNU make. On Windows, run `winget install ezwinports.make`.

### 1. Database: Neon Postgres with pgvector

1. Create a project at [neon.com](https://neon.com). Pick the region
   nearest to you: every search makes a few round trips to the database.
2. Under **Connect**, copy the connection string (it starts with
   `postgresql://`).

Nothing else to set up. Neon supports pgvector, and the backend runs
`CREATE EXTENSION IF NOT EXISTS vector` and its own migrations
(`backend/migrations/*.sql`) every time it starts.

### 2. Model gateway: Experiential Labs key

ConstiChat calls a free chat model, `gpt-6-luna`, through the Experiential
Labs gateway, which is OpenAI-compatible. Keep the key outside the project, in
a file named `.explabs.env` in your home folder:

```
EXPLABS_API_KEY=xpl_...
```

The backend reads it from there. The key stays on the server and never
reaches the browser. `uv run --project backend python scripts/list_models.py`
lists the models your key can use, without printing the key.

### 3. Backend settings: `backend/.env`

Copy `backend/.env.example` to `backend/.env` and fill in the first two
settings. `backend/.env` is git-ignored: never commit it.

| Variable | What it is |
|---|---|
| `DATABASE_URL` | The Neon connection string from step 1 |
| `ADMIN_TOKEN` | Any long random string. `POST /ingest` requires it and stays off while it is empty. Make one with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `CHAT_MODEL` | Default `gpt-6-luna` |
| `EMBEDDINGS_PROVIDER` | `local` (FastEmbed, free, the default) or `explabs` (paid). Each provider has its own table, so re-ingest after switching. |
| `CORS_ORIGINS` | Where the frontend runs. Default `["http://localhost:3000"]` |
| `CHAT_RATE_LIMIT_PER_MINUTE` | Default 5 |
| `ANSWER_CACHE_TTL_SECONDS` | Default 3600 |
| `MAX_UPLOAD_MB` | Default 10 |

The example file explains the chunk-size settings.

### 4. Frontend settings (optional)

The frontend expects the API at `http://127.0.0.1:8000`. If yours runs
somewhere else, copy `frontend/.env.example` to `frontend/.env.local` and
change `NEXT_PUBLIC_API_URL`.

### 5. Install, load the Constitution, run

```
make install
make ingest
make dev
```

Then open <http://localhost:3000>.

`make ingest` loads `data/raw/constitution_en.html`, the English text from
bdlaws.minlaw.gov.bd (Act 367). The first run also downloads the embedding
model (about 65 MB) into `backend/.cache/`.

## Deploy to Vercel

[vercel.json](vercel.json) deploys both parts as one project on one domain:
the web app at `/` and the API at `/api`. This uses
[Vercel Services](https://vercel.com/docs/services), which is in beta.

1. Run `make ingest` on your computer first. The deployed site reads the same
   database, so the Constitution must already be in it.
2. Import the repository in Vercel and keep the root directory as it is.
3. Add two environment variables, `DATABASE_URL` and `EXPLABS_API_KEY`, with
   the values you use locally. Leave `ADMIN_TOKEN` out.
4. Deploy, then open `/api/health` on your new domain. It should say
   `"status": "ok"`.

The deployed site is read-only: visitors can ask questions, but uploading and
deleting are off, because there is no sign-in and no disk to keep files on. A
file you add on your computer is used by the deployed site too, and its name
and text become public there.

## Commands

Run these from the repo root. `make` on its own lists them.

| Command | What it does |
|---|---|
| `make install` | Install the Python and Node dependencies |
| `make dev` | Run the API (port 8000) and the web app (port 3000) together. Ctrl+C stops both. |
| `make api` / `make web` | Run one of them |
| `make ingest` | Load every file in `data/raw` into the database. Safe to repeat. |
| `make eval` | Score retrieval on `data/eval/questions.jsonl`. No model calls. |
| `make eval-answers` | Also ask the model every question, with a pause between calls (uses free-tier tokens) |
| `make test` | Run the backend tests |
| `make lint` | ruff for Python; eslint and tsc for TypeScript |

## API

The backend runs on <http://127.0.0.1:8000>. Interactive docs are at
`/docs`.

| Method and path | What it does |
|---|---|
| `GET /health` | Checks the database, pgvector and the gateway. Shows only the first 8 characters of the key. |
| `POST /chat` | Answers a question as a Server-Sent Events stream. Body: `{"question": "...", "history": [{"role": "user", "content": "..."}], "document_ids": []}`. `history` and `document_ids` are optional; `document_ids` limits the search to those documents. |
| `GET /articles/{no}` | One article's full text, e.g. `/articles/27` or `/articles/2A` |
| `GET /documents` | Every document with its status (`processing`, `ready`, `failed`) and passage count |
| `POST /documents/upload` | Form field `file`: a PDF, `.md` or `.txt` file of at most 10 MB. Returns at once (202); the file is processed in the background. |
| `DELETE /documents/{id}` | Deletes an uploaded document and its passages. Files in `data/raw` are only removed from the database. |
| `POST /ingest` | Re-ingests `data/raw`. Requires the header `X-Admin-Token: <ADMIN_TOKEN>`. |

For example, in a shell where `$ADMIN_TOKEN` holds the token:

```
curl -N http://127.0.0.1:8000/chat -H "Content-Type: application/json" -d '{"question": "Is freedom of the press guaranteed?"}'
curl -X POST http://127.0.0.1:8000/ingest -H "X-Admin-Token: $ADMIN_TOKEN"
```

## Tests

`make test` runs 87 pytest tests. They need no database and no model: the
code that would call them gets stand-ins instead.

- **Parser**: the Constitution's articles, Parts and Chapters, inserted
  articles such as 2A, omitted provisions, amendment notes
- **Chunker**: one passage per article, splitting of long articles, PDF page
  numbers, stable content hashes
- **Retrieval**: finding article numbers in a question, the keyword query,
  citation labels, prompt context and history
- **Retrieval fusion**: reciprocal rank fusion with the app's settings; named
  articles first, then search hits without repeats; the document filter on
  both routes
- **Ingestion pipeline**: text files, empty files, byte-order marks, error
  messages
- **API routes**: `/chat` streaming, errors, caching and rate limits;
  uploads (wrong type, too large, empty, unsafe file names), listing,
  deleting, and `/ingest` with a missing or wrong token

`make lint` runs ruff, eslint and the TypeScript compiler.

## Eval results

`make eval` scores retrieval on 24 questions with known answers, plus one
that the Constitution can't answer. Most are paraphrased the way people ask
("Can the police keep someone locked up without telling them why?") rather
than quoting the text. The latest run is in
[data/eval/results.md](data/eval/results.md), and what was learned from the
experiments is in [data/eval/notes.md](data/eval/notes.md).

Final run, 2026-12-08: local bge-small embeddings, `gpt-6-luna`, the
Constitution only.

**Retrieval**: top 5 passages, no model calls. hit@5 is the share of
questions with an expected article in the top 5. MRR averages 1/rank of the
first expected article (1.0 means it always came first).

| Setup | hit@5 | MRR | Avg. time |
|---|---|---|---|
| Vector search only | 1.00 | 0.89 | 0.8 s |
| Full-text search only | 0.12 | 0.12 | 1.1 s |
| Hybrid (vector and full text, RRF) | 1.00 | 0.89 | 1.3 s |
| Hybrid plus named-article lookup (what `/chat` uses) | 1.00 | 0.92 | 1.2 s |

The expected article was ranked first for 21 of the 24 questions, second for
two, and fifth for one ("Can the President make laws while Parliament is
dissolved?", Art. 93).

**Answers** (`make eval-answers`):

- 24 of 24 answers cite an expected article.
- 25 of 25 cite only passages they were given; no invented article numbers.
- 25 of 25 end with the "not legal advice" line.
- The question the Constitution can't answer ("What is the population of
  Dhaka today?") gets a plain refusal with no citations.
- A complete answer (retrieval and model, not streamed) took 2.6 to 8.7
  seconds, 3.4 s for the median question.

The eval is small, 25 questions written while building the app, so treat
it as a regression check rather than a benchmark.

## Security

- **Secrets stay out of the repo.** `backend/.env` and `.explabs.env` are
  git-ignored; only the `.env.example` templates are committed.
- **The gateway key stays on the server.** The browser talks only to the
  backend, and the key's first 8 characters are the most that is ever shown.
- **Uploads are private to your machine and database.** `data/uploads/` is
  git-ignored. File type, size and name are checked on upload.
- **Questions are stored.** Every question and answer goes into the
  `chat_logs` table of your database.
- **There is no sign-in.** On Vercel, uploads, deletes and `POST /ingest` are
  therefore off. Hosting the API anywhere else? Set `SERVERLESS=true` or add
  authentication first.

If a key ever ends up in a commit, replace the key. Deleting the file is not
enough, because it stays in the git history.

## Known limitations

- **No sign-in.** Anyone who can reach the API can upload and delete
  documents. Only `POST /ingest` is protected. Run it on your own machine or
  behind your own authentication.
- **Follow-up questions are slower.** Rewriting a follow-up into a
  standalone question is a model call of its own. The first word appears
  after about 8 to 11 seconds instead of 2 to 5.
- **The database is far away.** The Neon project is in us-east-1. During
  development each round trip took 270 to 1,200 ms, and a hybrid search
  needs several. A region closer to the server would be the biggest speed-up.
- **Keyword search rarely helps.** langchain-postgres builds the full-text
  query with `plainto_tsquery`, which matches only passages that contain
  every word of the question. Vector search does nearly all the work; see
  `data/eval/notes.md`.
- **Scanned PDFs can't be read.** There is no OCR. A PDF of page images
  shows "No text found in this file."
- **The chat searches every document.** The API can limit a question to
  chosen documents (`document_ids`), but the chat page has no control for
  that yet.
- **Same file name, same document.** Uploading a file with the name of an
  earlier upload replaces it.
- **One server process.** Uploads are processed inside the API process. If
  it restarts mid-file, that upload is marked failed and has to be uploaded
  again. The rate limit and the answer cache are in memory, so they reset
  on restart and aren't shared between processes.
- **English only.** The Bangla text isn't loaded, and bge-small is an
  English model.
- **Free-tier limits.** When the gateway's rate limit is hit, the chat says
  the service is busy and suggests waiting a minute.
- In development, Next.js logs a warning about the `<script>` tag that sets
  the theme before the first paint. It's harmless and doesn't appear in
  production builds.
