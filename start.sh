#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "First-time setup (a few minutes)..."
  (python3.12 -m venv .venv || python3.11 -m venv .venv || python3 -m venv .venv)
  .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt
fi
if [ ! -f .env ]; then cp .env.example .env; echo "Put your free API key in .env (LLM_API_KEY), then run ./start.sh again."; exit; fi
.venv/bin/python server.py
