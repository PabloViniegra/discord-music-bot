# Makefile for Discord Music Bot
# Provides convenient commands for development and testing

.PHONY: help install test test-cov test-watch lint format type-check clean run

# Default target
help:
	@echo "Discord Music Bot - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install       Install all dependencies"
	@echo "  make install-dev   Install with dev dependencies"
	@echo ""
	@echo "Testing:"
	@echo "  make test          Run all tests"
	@echo "  make test-cov      Run tests with coverage report"
	@echo "  make test-watch    Run tests in watch mode"
	@echo "  make test-fast     Run tests without coverage"
	@echo ""
	@echo "Code Quality:"
	@echo "  make lint          Run ruff linter"
	@echo "  make format        Format code with ruff"
	@echo "  make type-check    Run mypy type checker"
	@echo "  make check-all     Run all checks (lint + type + test)"
	@echo ""
	@echo "Running:"
	@echo "  make run           Run the bot"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean         Remove cache and build files"

# Installation
install:
	uv sync

install-dev:
	uv sync --extra dev

# Testing
test:
	uv run pytest -v

test-cov:
	uv run pytest --cov=src --cov-report=html --cov-report=term-missing
	@echo ""
	@echo "Coverage report generated in htmlcov/index.html"

test-watch:
	uv run pytest-watch

test-fast:
	uv run pytest -v --no-cov

test-file:
	@if [ -z "$(FILE)" ]; then \
		echo "Usage: make test-file FILE=tests/test_utils.py"; \
	else \
		uv run pytest -v $(FILE); \
	fi

# Code quality
lint:
	uv run ruff check .

format:
	uv run ruff format .

type-check:
	uv run mypy src/

check-all: lint type-check test

# Running
run:
	uv run bot

# Cleanup
clean:
	rm -rf .pytest_cache
	rm -rf htmlcov
	rm -rf .coverage
	rm -rf coverage.xml
	rm -rf .mypy_cache
	rm -rf .ruff_cache
	rm -rf dist
	rm -rf build
	rm -rf *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.log" -delete

# Development workflow
dev-setup: install-dev
	@echo "Development environment ready!"
	@echo "Run 'make test' to verify setup"

# Pre-commit checks
pre-commit: format lint type-check test-fast
	@echo "Pre-commit checks passed!"
