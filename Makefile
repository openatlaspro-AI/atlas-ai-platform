.PHONY: install data demo serve eval eval-openai test lint fmt docker

install:
	uv venv && . .venv/bin/activate && uv pip install -e ".[dev]"

data:
	python scripts/build_data.py

# Run the vertical slice on a sample question with the deterministic stub.
demo:
	atlas run "Which carriers on the Toronto to Detroit lane have the best on-time rate?"

# Start the FastAPI gateway (stub provider by default).
serve:
	uvicorn atlas.apps.gateway.main:app --host 0.0.0.0 --port 8000

# Real eval — deterministic stub (offline, safe for CI).
eval:
	python scripts/run_eval.py

# Real eval — OpenAI (needs OPENAI_API_KEY in env). These are the committed receipts.
eval-openai:
	ATLAS_LLM_PROVIDER=openai ATLAS_OPENAI_API_KEY=$${OPENAI_API_KEY} python scripts/run_eval.py

test:
	pytest

lint:
	ruff check .

fmt:
	ruff format .

docker:
	docker compose up --build
