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
py="$root/runtime/venv/bin/python"
engine=rust-srec.service
if [[ -f /etc/systemd/system/$web ]] && grep -Fq 'bili-recorder.service' "/etc/systemd/system/$web"; then
  engine=bili-recorder.service
fi
units=("$engine" "$web" bili-worker.service)
# Read only the two documented path assignments. Never execute service.env as shell code.
load_paths() {
  local line path
  BILI_ARCHIVE=/data/share/直播录播
  SREC_OUTPUT="$root/runtime/rust-srec/output"
  if [[ -f $root/runtime/service.env ]]; then
    while IFS= read -r line || [[ -n $line ]]; do
      case "$line" in
        BILI_ARCHIVE=*) BILI_ARCHIVE=${line#*=} ;;
        SREC_OUTPUT=*) SREC_OUTPUT=${line#*=} ;;
      esac
    done < "$root/runtime/service.env"
  fi
  for path in "$BILI_ARCHIVE" "$SREC_OUTPUT"; do
    [[ $path =~ ^/[[:alnum:]_./-]+$ && $(realpath -m "$path") == "$path" ]] || {
      echo '存储目录必须是无空格、无引号的绝对路径，不能使用符号链接'; exit 1;
    }
  done
  export BILI_ARCHIVE SREC_OUTPUT
}
write_unit() {
  local name=$1 template=$1
  if [[ $name == "$web" ]]; then template=live-study.service; fi
  sed "s|@ROOT@|$root|g; s|live-study.service|$web|g; s|@OUTPUT@|$SREC_OUTPUT|g" "deploy/$template" | sudo tee "/etc/systemd/system/$name" >/dev/null
}
preflight() {
  [[ $(id -un) == ubuntu && "$root" =~ ^/[a-zA-Z0-9_./-]+$ ]] || { echo '需由 ubuntu 用户在无空格的标准目录运行'; exit 1; }
  test -s "$root/releases/current/index.html"
  test -x "$py"
  load_paths
  mkdir -p "$BILI_ARCHIVE" "$SREC_OUTPUT"
  [[ -w $BILI_ARCHIVE && -w $SREC_OUTPUT ]] || { echo '无法写入归档或原片目录'; exit 1; }
  if [[ -e /etc/systemd/system/rust-srec.service ]] && ! grep -Fqx "WorkingDirectory=$root/runtime/rust-srec" /etc/systemd/system/rust-srec.service; then
    echo '已存在其他 rust-srec 服务，停止安装'; exit 1
  fi
  ./scripts/prepare-rust.sh
}
start_engine() {
  write_unit rust-srec.service
  sudo systemctl daemon-reload
  sudo systemctl start rust-srec.service
  "$py" -m backend.rust_setup
}
restore_units() {
  local dir=$1
  [[ $dir == "$root/runtime/migration."* && -f $dir/$web && -f $dir/bili-worker.service && -f $dir/bili-recorder.service ]] || {
    echo '缺少旧版服务备份'; return 1;
  }
  sudo systemctl stop "$web" bili-worker.service
  if ! "$py" -m backend.rust_migrate deactivate; then
    echo '无法确认新引擎是否空闲，保留其运行状态，请检查后再回退'
    sudo systemctl start "$web" bili-worker.service
    return 1
  fi
  sudo systemctl disable --now rust-srec.service
  for name in "$web" bili-worker.service bili-recorder.service; do
    sudo install -m 0644 "$dir/$name" "/etc/systemd/system/$name"
  done
  sudo systemctl daemon-reload
  sudo systemctl enable --now bili-recorder.service "$web" bili-worker.service
}
case "${1:-status}" in
  install)
    [[ $engine == rust-srec.service ]] || { echo '检测到旧服务，请使用 migrate'; exit 1; }
    preflight
    start_engine
    write_unit "$web"
    write_unit bili-worker.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now "${units[@]}"
    ;;
  migrate)
    [[ $engine == bili-recorder.service ]] || { echo '仅支持从旧版服务迁移'; exit 1; }
    preflight
    "$py" -m backend.rust_migrate idle
    backup=$(mktemp -d "$root/runtime/migration.XXXXXXXX")
    echo "回退备份 $backup"
    cp /etc/systemd/system/{"$web",bili-worker.service,bili-recorder.service} "$backup/"
    readlink -f "$root/releases/current" > "$backup/previous-release"
    "$py" -m backend.rust_migrate backup "$backup"
    start_engine
    "$py" -m backend.rust_migrate stage
    "$py" -m backend.rust_migrate idle
    # The old units still exist unchanged up to this point.
    sudo systemctl stop "$web" bili-worker.service
    if ! "$py" -m backend.rust_migrate idle; then
      sudo systemctl start "$web" bili-worker.service
      exit 1
    fi
    trap 'echo "切换失败，尝试恢复旧服务"; restore_units "$backup"' ERR
    sudo systemctl disable --now bili-recorder.service
    write_unit "$web"
    write_unit bili-worker.service
    sudo systemctl daemon-reload
    "$py" -m backend.rust_migrate activate
    sudo systemctl enable --now rust-srec.service "$web" bili-worker.service
    trap - ERR
    ;;
  rollback)
    [[ $engine == rust-srec.service && -n ${2:-} ]] || { echo '请指定迁移备份目录'; exit 1; }
    "$py" -m backend.rust_migrate check-rollback
    restore_units "$(realpath "$2")"
    ;;
  backup|reindex)
    load_paths
    "$py" -m backend.maintenance "$1"
    ;;
  restart-app) sudo systemctl restart "$web" bili-worker.service ;;
  status) systemctl --no-pager --lines=0 status "${units[@]}" ;;
  start|stop|restart) sudo systemctl "$1" "${units[@]}" ;;
  uninstall)
    sudo systemctl disable --now "${units[@]}"
    for name in "${units[@]}"; do
      sudo rm -f "/etc/systemd/system/$name"
    done
    sudo systemctl daemon-reload
    echo '已移除服务注册。项目、运行数据及归档全部保留。'
    ;;
  *) echo '用法：service.sh {install|migrate|rollback|backup|reindex|status|start|stop|restart|restart-app|uninstall}'; exit 2 ;;
esac
