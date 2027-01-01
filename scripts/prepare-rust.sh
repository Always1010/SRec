#!/usr/bin/env bash
# Install the pinned backend only. Never start services or change existing accounts.
set -euo pipefail
umask 077
exec python3 "$(dirname "$0")/artifacts.py" --engine-only
