#!/usr/bin/env bash
# First install, Ubuntu 24.04 ARM64 (dotprod) or x86_64. No global package installs.
set -euo pipefail
cd "$(dirname "$0")"/../..
root=$PWD
mkdir -p runtime/{cache,downloads,logs,processing,recorder} models vendor/{bin,llama} releases
(umask 077; python3 code/scripts/artifacts.py)
if [[ ! -x vendor/bin/ffmpeg || ! -x vendor/bin/ffprobe ]]; then
  tar -xJf runtime/downloads/ffmpeg.tar.xz --strip-components=2 -C vendor/bin --wildcards '*/bin/ffmpeg' '*/bin/ffprobe'
fi
if [[ ! -x vendor/bin/llama-cli ]]; then
  tar -xzf runtime/downloads/llama.tgz -C vendor/llama --strip-components=1
  ln -sfn ../llama/llama-cli vendor/bin/llama-cli
fi
if [[ ! -x vendor/bin/whisper-cli ]]; then
  tar xzf runtime/downloads/whisper.tgz -C runtime/downloads
  path=runtime/downloads/whisper.cpp-1.9.6
  cpu=(-DGGML_NATIVE=ON)
  if [[ $(uname -m) == aarch64 ]]; then
    cpu=(-DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod)
  fi
  cmake -S "$path" -B "$path/build" -DCMAKE_BUILD_TYPE=Release "${cpu[@]}" -DWHISPER_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF
  nice -n 12 cmake --build "$path/build" -j 3 --target whisper-cli
  cp "$path/build/bin/whisper-cli" vendor/bin/
fi
[[ -x runtime/venv/bin/python ]] || python3 -I -m venv runtime/venv
runtime/venv/bin/python -I -m pip install --cache-dir runtime/cache -r code/deploy/requirements.lock
runtime/venv/bin/python -I -m pip check
npm --prefix code/frontend ci --cache "$root/runtime/npm-cache" --no-audit --no-fund
code/scripts/publish-web.sh
