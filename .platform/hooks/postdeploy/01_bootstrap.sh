#!/bin/bash
set -euo pipefail

cd /var/app/current
export PYTHONPATH=src

# Idempotent: seeds sample docs, entities, and demo matches when tables are empty.
/var/app/venv/*/bin/python scripts/bootstrap_deploy_demo.py
