.PHONY: setup data practice verify site check

setup: ## Install both halves
	cd engine && uv sync --all-groups --extra llm
	cd web && npm ci

data: ## Download the official grid data and check its fingerprints
	cd engine && uv run errata data

practice: ## Try ideas on the 2025 window, which never counts as evidence
	cd engine && uv run errata practice

verify: ## Check that nobody has edited the record
	cd engine && uv run errata verify

site: ## Run the website at http://localhost:3000
	cd web && npm run dev

check: ## Everything CI runs
	cd engine && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest && uv run errata verify
	cd web && npm run lint && npm run typecheck && npm test && npm run build
