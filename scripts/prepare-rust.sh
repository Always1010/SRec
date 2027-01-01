#!/usr/bin/env bash
# Install the pinned backend only. Never start services or change existing accounts.
set -euo pipefail
cd "$(dirname "$0")"/../..
[[ $(uname -m) == aarch64 ]] || { echo '需要 Linux ARM64'; exit 1; }
umask 077
dest=vendor/rust-srec-0.9.4
state=runtime/rust-srec
mkdir -p "$dest" "$state"/{output,logs}
digest=42d40076cc9fa8998b01d8a3fd60706ff9eb72dca307687f62b696402b72c4aa
verify() { printf '%s  %s\n' "$digest" "$1" | sha256sum -c -; }
if [[ ! -e $dest/rust-srec ]]; then
  temp=$(mktemp "$dest/.download.XXXXXX")
  trap 'rm -f "$temp"' EXIT
  curl -fsSL --retry 3 --connect-timeout 20 --max-time 600 \
    https://github.com/hua0512/rust-srec/releases/download/rust-srec-v0.9.4/rust-srec-aarch64-unknown-linux-gnu -o "$temp"
  verify "$temp"
  chmod 700 "$temp"
  mv -T "$temp" "$dest/rust-srec"
fi
verify "$dest/rust-srec"
if [[ ! -e $state/engine.env ]]; then
  [[ ! -e $state/engine.db ]] || { echo '请从备份恢复 engine.env，不能为已有库重建密钥'; exit 1; }
  python3 - "$state" <<'PY'
from pathlib import Path
import secrets, sys
with (Path(sys.argv[1]) / 'engine.env').open('x') as out:
    for key in ('JWT_SECRET', 'SESSION_SECRET'):
        print(f'{key}={secrets.token_hex(48)}', file=out)
PY
fi
