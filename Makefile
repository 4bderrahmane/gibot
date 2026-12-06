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

# Each corpus has its own vectors and conversation history. Keep the sample demo intact.
SCHOOL_ENV = APP_NAME="ENSAB public archive" DATA_RAW_DIR=data/ensab/school QDRANT_URL= \
	QDRANT_PATH=data/storage/school/qdrant CHECKPOINT_DB_PATH=data/storage/school/chat.sqlite \
	EMBEDDING_PROVIDER=fastembed EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
PRACTICE_ENV = APP_NAME="Fictional practice" DATA_RAW_DIR=data/ensab/practice QDRANT_URL= \
	QDRANT_PATH=data/storage/practice/qdrant CHECKPOINT_DB_PATH=data/storage/practice/chat.sqlite \
	EMBEDDING_PROVIDER=fastembed EMBEDDING_MODEL=BAAI/bge-small-en-v1.5

.PHONY: serve-school serve-practice index-school index-practice
serve-school:
	@test -d data/ensab/school || { echo "Extract the school corpus first. See data/ensab/README.md"; exit 1; }
	$(SCHOOL_ENV) uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

serve-practice:
	@test -d data/ensab/practice || uv run python scripts/generate_practice.py
	$(PRACTICE_ENV) uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

index-school:
	$(SCHOOL_ENV) uv run python scripts/ingest.py --reset

index-practice:
	@test -d data/ensab/practice || uv run python scripts/generate_practice.py
	$(PRACTICE_ENV) uv run python scripts/ingest.py --reset
