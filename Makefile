.PHONY: setup data weather practice live verify site check

setup: ## Install both halves
	cd engine && uv sync --all-groups --extra llm --extra train
	cd web && npm ci

data: ## Download the official grid data and check its fingerprints
	cd engine && uv run errata data

weather: ## Download three years of overnight weather forecasts (about 40 minutes)
	cd engine && uv run errata weather

practice: ## Play a practice season, which never counts as evidence
	cd engine && uv run errata practice --weather --writer network

live: ## One morning of the live season
	cd engine && uv run errata live

verify: ## Check that nobody has edited the record
	cd engine && uv run errata verify

site: ## Run the website at http://localhost:3000
	cd web && npm run dev

check: ## Everything CI runs
	cd engine && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest && uv run errata verify
	cd web && npm run lint && npm run typecheck && npm test && npm run build
