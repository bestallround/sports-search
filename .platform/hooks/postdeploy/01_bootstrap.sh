#!/bin/bash
set -euo pipefail

cd /var/app/current
export PYTHONPATH=src

# Idempotent: applies Alembic migrations, then upserts demo documents/entities/matches.
/var/app/venv/*/bin/python scripts/bootstrap_deploy_demo.py
