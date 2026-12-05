.PHONY: setup sample-docs ingest serve test eval eval-full lint

setup:
	uv sync
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example (remember to add GOOGLE_API_KEY)"; fi

sample-docs:
	uv run python scripts/generate_sample_docs.py

ingest:
	uv run python scripts/ingest.py

serve:
	uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test:
	uv run pytest -v

eval:
	uv run python eval/evaluate.py --mode retrieval

eval-full:
	uv run python eval/evaluate.py --mode full

lint:
	uv run ruff check .
