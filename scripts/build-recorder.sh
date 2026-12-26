#!/usr/bin/env bash
# Produce a new self-contained service. Leave the running engine untouched.
set -euo pipefail
cd "$(dirname "$0")"/../recorder
root=$(realpath ../..)
runtime="$root/runtime"
if [[ -x "$runtime/dotnet/dotnet" ]]; then
  export DOTNET_ROOT="$runtime/dotnet"
  dotnet="$DOTNET_ROOT/dotnet"
elif command -v dotnet >/dev/null; then
  dotnet=$(realpath "$(command -v dotnet)")
else
  echo '找不到 .NET SDK 8.0.428。请参阅 recorder/README.md。' >&2
  exit 1
fi
export DOTNET_CLI_HOME="$runtime/dotnet-home" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
export HOME="$DOTNET_CLI_HOME" XDG_DATA_HOME="$DOTNET_CLI_HOME/data" XDG_CONFIG_HOME="$DOTNET_CLI_HOME/config"
export NUGET_PACKAGES="$runtime/nuget/packages" NUGET_HTTP_CACHE_PATH="$runtime/nuget/http"
export NUGET_PLUGINS_CACHE_PATH="$runtime/nuget/plugins"
mkdir -p "$DOTNET_CLI_HOME" "$root/vendor"
"$dotnet" restore BililiveRecorder.Cli -r linux-arm64 -p:SelfContained=true --locked-mode >&2
dest=$(mktemp -d "$root/vendor/recorder-build.XXXXXXXX")
"$dotnet" publish BililiveRecorder.Cli --no-restore -c Release -r linux-arm64 --self-contained true -o "$dest" >&2
test -x "$dest/BililiveRecorder.Cli"
cp -r ../LICENSE ../NOTICE.md ../licenses "$dest/"
python3 ../scripts/recorder-notices.py "$dest" "$NUGET_PACKAGES"
printf '%s\n' "$dest"
