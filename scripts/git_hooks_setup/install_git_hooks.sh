#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel)"
SOURCE_HOOK="$REPO_ROOT/scripts/git_hooks_setup/pre-commit"

if [[ ! -f "$SOURCE_HOOK" ]]; then
    echo "Error: Pre-commit hook not found: $SOURCE_HOOK" >&2
    exit 1
fi

cd "$REPO_ROOT"
# Get Git hooks directory relative to repository root.
HOOKS_DIR="$REPO_ROOT/.git/hooks"

mkdir -p "$HOOKS_DIR"

cp "$SOURCE_HOOK" "$HOOKS_DIR/pre-commit"

chmod +x "$HOOKS_DIR/pre-commit"

echo "Git pre-commit hook installed successfully."
echo "Location: $HOOKS_DIR/pre-commit"