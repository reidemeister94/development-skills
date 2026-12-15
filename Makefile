.DEFAULT_GOAL := help
.PHONY: help install lock upgrade lint test cov check audit clean bump push-tag

help: ## Show available commands.
	@awk -F ':.*## ' '/^[a-z-]+:.*## / {printf "  make %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install locked development tools and both Git hooks.
	uv sync --locked
	uv run --frozen pre-commit install --hook-type pre-commit --hook-type commit-msg

lock: uv.lock ## Resolve changes to pyproject.toml.

uv.lock: pyproject.toml
	uv lock

upgrade: ## Refresh compatible dependency versions.
	uv lock --upgrade

lint: ## Check style, formatting, types and workflows.
	uv run --frozen ruff check .
	uv run --frozen ruff format --check .
	uv run --frozen ty check
	uv run --frozen ty check hooks/antigravity
	uv run --frozen zizmor --offline .github/workflows

test: ## Check documentation, plugin behavior and CLI entry points without paid sessions.
	uv run --frozen python scripts/check_docs.py .
	uv run --frozen pytest -q
	uv run --frozen python scripts/plugin_eval.py --help >/dev/null
	@for hook in hooks/*; do if head -1 "$$hook" | grep -q 'env bash'; then bash -n "$$hook" || exit 1; fi; done

cov: ## Report test coverage for repository tools.
	uv run --frozen pytest --cov=scripts --cov-report=term-missing

check: lint test ## Run all local quality checks.

audit: ## Check locked dependencies for reported vulnerabilities.
	uv export --frozen --no-emit-project --no-hashes | uv run --frozen pip-audit --no-deps --disable-pip -r -

bump: ## Create a version commit and annotated tag with Commitizen.
	uv run --frozen cz bump

push-tag: ## Publish main and its annotated tags.
	git push --follow-tags origin main

clean: ## Remove generated local test and formatter caches.
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov
	find scripts skills tests -type d -name __pycache__ -prune -exec rm -rf {} +
