#!/usr/bin/env bash
# First install, Ubuntu 24.04 ARM64 with ASIMDDP. No global package installs.
set -euo pipefail
cd "$(dirname "$0")"/../..
[[ $(uname -m) == aarch64 ]] && grep -qw asimddp /proc/cpuinfo || { echo '需要支持 dotprod 的 ARM64 处理器'; exit 1; }
root=$PWD
mkdir -p runtime/{cache,downloads,logs,processing,recorder} models vendor/{bin,recorder,llama} releases
fetch() {
  if [[ ! -f "$1" ]]; then
    curl -fLSs --retry 3 --connect-timeout 20 --max-time 2400 "$2" -o "$1.part"
    mv "$1.part" "$1"
  fi
}
fetch runtime/downloads/recorder.zip https://github.com/BililiveRecorder/BililiveRecorder/releases/download/v2.20.0/BililiveRecorder-CLI-linux-arm64.zip
fetch runtime/downloads/ffmpeg.tar.xz https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-25-12-42/ffmpeg-n8.1.4-49-gaa9f7a5289-linuxarm64-gpl-8.1.tar.xz
fetch runtime/downloads/whisper.tgz https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.6
fetch runtime/downloads/llama.tgz https://github.com/ggml-org/llama.cpp/releases/download/b13710/llama-b13710-bin-ubuntu-arm64.tar.gz
fetch models/ggml-base.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin
fetch models/qwen.gguf https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
sha256sum --check code/deploy/artifacts.sha256
if [[ ! -x vendor/recorder/BililiveRecorder.Cli ]]; then
  unzip -qo runtime/downloads/recorder.zip -d vendor/recorder
  chmod +x vendor/recorder/BililiveRecorder.Cli
fi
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
  cmake -S "$path" -B "$path/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod -DWHISPER_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF
  nice -n 12 cmake --build "$path/build" -j 3 --target whisper-cli
  cp "$path/build/bin/whisper-cli" vendor/bin/
fi
[[ -x runtime/venv/bin/python ]] || python3 -I -m venv runtime/venv
runtime/venv/bin/python -I -m pip install --cache-dir runtime/cache -r code/deploy/requirements.lock
runtime/venv/bin/python -I -m pip check
npm --prefix code/frontend ci --cache "$root/runtime/npm-cache" --no-audit --no-fund
code/scripts/publish-web.sh
