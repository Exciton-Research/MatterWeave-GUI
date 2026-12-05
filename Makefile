.DEFAULT_GOAL := help
PYTHON ?= python3
NPM ?= npm
VENV ?= .venv
ENGINE ?= ../matterweave
ENGINE_URL ?= https://github.com/Exciton-Research/MatterWeave.git
WORKSPACE ?= ..
PORT ?= 8765
BROWSER ?= 1
FRONTEND_PORT ?= 3000
export PATH := $(abspath $(VENV)/bin):$(PATH)
export TMPDIR ?= $(abspath build/tmp)

.PHONY: help scratch engine venv launch install install-python install-frontend build up api-dev dev check

help:
	@echo "make launch     Get/install both Python packages and open the bundled workbench"
	@echo "make install    Install Python packages and frontend build dependencies"
	@echo "make build      Build and bundle the React/Next.js frontend"
	@echo "make up         Start the installed workbench (Ctrl+C stops it)"
	@echo "make api-dev    Start the Python API for Next.js development"
	@echo "make dev        Start Next.js hot reload in a second terminal"
	@echo "make check      Check TypeScript and run the Python and frontend tests"
	@echo "Overrides: PYTHON, NPM, VENV, ENGINE, ENGINE_URL, WORKSPACE, PORT, BROWSER, FRONTEND_PORT"

scratch:
	@mkdir -p "$(TMPDIR)"

engine: scratch
	@if test ! -f "$(ENGINE)/pyproject.toml"; then git clone --depth 1 "$(ENGINE_URL)" "$(ENGINE)"; fi

launch:
	$(MAKE) engine
	$(MAKE) install-python
	$(MAKE) up

venv: scratch
	@"$(VENV)/bin/python" -m pip --version >/dev/null 2>&1 || "$(PYTHON)" -m venv "$(VENV)"

install-python: venv
	"$(VENV)/bin/python" -m pip install -e "$(ENGINE)[arrays]" -e .

install-frontend: scratch
	$(NPM) --prefix frontend ci

install: install-python install-frontend

build: scratch
	$(NPM) --prefix frontend run build

up: scratch
	"$(VENV)/bin/python" -m matterweave_gui --workspace "$(WORKSPACE)" --port "$(PORT)" $(if $(filter 0,$(BROWSER)),--no-browser,)

api-dev: scratch
	"$(VENV)/bin/python" -m matterweave_gui --workspace "$(WORKSPACE)" --port "$(PORT)" --no-browser --frontend-origin "http://127.0.0.1:$(FRONTEND_PORT)"

dev: scratch
	MATTERWEAVE_API_URL="http://127.0.0.1:$(PORT)" $(NPM) --prefix frontend run dev -- --port "$(FRONTEND_PORT)"

check: scratch
	$(NPM) --prefix frontend run typecheck
	$(NPM) --prefix frontend test
	"$(VENV)/bin/python" -m unittest discover -s tests -v
