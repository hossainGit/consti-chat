# ConstiChat: the everyday commands. Run them from the repo root, e.g. `make dev`.
#
# Needs GNU make, uv (Python) and Node.js. Every recipe is one plain command,
# so it runs the same whether make hands it to cmd.exe (Windows) or sh
# (macOS, Linux, Git Bash).

.DEFAULT_GOAL := help
.PHONY: help install dev api web ingest eval eval-answers test lint

help:
	$(info make install       install the Python and Node dependencies)
	$(info make dev           run the API (port 8000) and the web app (port 3000) together)
	$(info make api           run only the API)
	$(info make web           run only the web app)
	$(info make ingest        load the files in data/raw into the database (safe to repeat))
	$(info make eval          score retrieval on data/eval/questions.jsonl (no model calls))
	$(info make eval-answers  also ask the model every question (uses free-tier tokens))
	$(info make test          run the backend tests)
	$(info make lint          check the code: ruff for Python, eslint and tsc for TypeScript)
	@cd .

install:
	uv sync --directory backend
	npm --prefix frontend install

# -j2 runs both servers at once; Ctrl+C stops both.
dev:
	$(MAKE) -j2 api web

# SelectorEventLoop: psycopg's async driver can't use Windows' default event
# loop. It works the same on macOS and Linux. No --reload: restart after
# changing backend code.
api:
	uv run --directory backend uvicorn app.main:app --port 8000 --loop asyncio:SelectorEventLoop

web:
	npm --prefix frontend run dev

ingest:
	uv run --project backend python scripts/ingest.py

eval:
	uv run --project backend python scripts/eval.py

# The pause between questions keeps within the free tier's rate limit.
eval-answers:
	uv run --project backend python scripts/eval.py --answers --delay 8

test:
	uv run --directory backend pytest -q

lint:
	uv run --project backend ruff check backend scripts
	uv run --project backend ruff format --check backend scripts
	npm --prefix frontend run lint
	cd frontend && npx tsc --noEmit
