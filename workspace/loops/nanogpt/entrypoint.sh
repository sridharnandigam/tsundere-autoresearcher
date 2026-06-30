#!/usr/bin/env bash
set -e

# Sync Python dependencies (fast on repeat runs if .venv already exists in mounted volume)
uv sync

exec claude --dangerously-skip-permissions -p "$*"
