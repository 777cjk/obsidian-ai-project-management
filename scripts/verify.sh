#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON_BIN=${PYTHON_BIN:-python3}
cd "$ROOT_DIR"

"$PYTHON_BIN" "$ROOT_DIR/scripts/verify.py" "$ROOT_DIR"

"$PYTHON_BIN" -m unittest discover -s tests -v

VALIDATOR=${SKILL_VALIDATOR:-}
if [ -n "$VALIDATOR" ]; then
    "$PYTHON_BIN" "$VALIDATOR" "$ROOT_DIR"
fi
