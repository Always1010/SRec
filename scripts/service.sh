#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"/..
root=$(realpath ..)
# Keep managing the installed unit when an existing site predates the project rename.
web=live-study.service
for file in /etc/systemd/system/*.service; do
  [[ -f "$file" && -r "$file" && ! -L "$file" ]] || continue
  if grep -Fqx "WorkingDirectory=$root/code" "$file" &&
     grep -Fq "ExecStart=$root/runtime/venv/bin/python -m uvicorn backend.app:app " "$file"; then
    web=${file##*/}
    break
  fi
done
units=(bili-recorder.service "$web" bili-worker.service)
case "${1:-status}" in
  install)
    [[ $(id -un) == ubuntu && "$root" =~ ^/[a-zA-Z0-9_./-]+$ ]] || { echo '需由 ubuntu 用户在无空格的标准目录运行'; exit 1; }
    test -s "$root/releases/current/index.html"
    test -x "$root/vendor/recorder/BililiveRecorder.Cli"
    mkdir -p /data/share/直播录播
    for name in "${units[@]}"; do
      template=$name
      if [[ $name == "$web" ]]; then template=live-study.service; fi
      sed "s|@ROOT@|$root|g; s|live-study.service|$web|g" "deploy/$template" | sudo tee "/etc/systemd/system/$name" >/dev/null
    done
    sudo systemctl daemon-reload
    sudo systemctl enable --now "${units[@]}"
    for _ in {1..20}; do curl -fsS http://127.0.0.1:2356/api/room >/dev/null 2>&1 && break; sleep 1; done
    if [[ ! -e "$root/runtime/initialized" ]]; then
      "$root/runtime/venv/bin/python" -m backend.recorder
      touch "$root/runtime/initialized"
    fi
    ;;
  restart-app) sudo systemctl restart "$web" bili-worker.service ;;
  status) systemctl --no-pager --lines=2 status "${units[@]}" ;;
  start|stop|restart) sudo systemctl "$1" "${units[@]}" ;;
  uninstall)
    sudo systemctl disable --now "${units[@]}"
    for name in "${units[@]}"; do
      sudo rm -f "/etc/systemd/system/$name"
    done
    sudo systemctl daemon-reload
    echo '已移除服务注册。项目、运行数据及归档全部保留。'
    ;;
  *) echo '用法：service.sh {install|status|start|stop|restart|restart-app|uninstall}'; exit 2 ;;
esac
