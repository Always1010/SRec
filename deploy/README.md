# SRec 部署与维护

[返回使用指南](../README.md)

## 首次安装

安装脚本面向 Ubuntu 24.04 ARM64，要求处理器支持 dotprod（`/proc/cpuinfo` 中有 `asimddp`）。使用有 sudo 权限的 `ubuntu` 用户执行，工作区路径只用英文字母、数字、点、下划线和连字符。

- 准备 Git、Python 3.12 和 venv、Node.js 22、npm、CMake、G++、Make、curl、tar、xz 和 [.NET SDK 8.0.428](../recorder/README.md)。SDK 可放在工作区的 `runtime/dotnet/`。
- 确认 `ubuntu` 能创建并写入 `/data/share/直播录播/`，归档盘剩余空间须超过 50 GiB 才会开始处理视频。
- 网站免登录。默认允许本机回环、`192.168.1.0/24` 和 `192.168.31.0/24`。使用其他网段时，请在启动前按下文配置访问范围。

将仓库克隆到工作区下的 **`code/`** 目录，脚本依赖这个目录名。以下以 `~/SRec` 为工作区，克隆后在 `~/SRec/code` 下执行命令。

```bash
git clone https://github.com/Always1010/SRec.git ~/SRec/code
cd ~/SRec/code
./scripts/prepare.sh
```

准备脚本下载并[校验程序和模型](artifacts.sha256)，构建录播姬、转写工具和网站。源码以外的文件放在 `code/` 同级的 `vendor/`、`models/`、`releases/` 和 `runtime/` 中。若下载地址失效，可从已有主机复制同版本的 `runtime/downloads/` 和 `models/` 后重试。

如需调整网段，在 `../runtime/service.env` 中设置 `BILI_NETWORKS`。例如，服务器和客户端都在 `192.168.10.0/24` 时使用以下配置。保留回环地址供录播姬回调。

```ini
BILI_NETWORKS=127.0.0.0/8,192.168.10.0/24
```

注册并启动三个 systemd 服务，检查状态。

```bash
./scripts/service.sh install
./scripts/service.sh status
```

打开 `http://服务器内网IP:8787/`，在「设置」检查录播姬连接、语音识别和总结模型。首次安装的监控列表为空。若返回 403，请用服务器内网 IP 访问，并确认服务端和客户端地址都在允许的网段内。

## 服务与更新

B 站由[录播姬](../recorder/README.md)独立录制，接口仅监听 `127.0.0.1:2356`。请保留默认文件名模板和 Webhook 设置，方便漏收通知时扫描已有录制文件。抖音由网站进程监控和录制。两个平台共用处理队列和视频库。

| 操作 | 命令 |
| --- | --- |
| 查看三个服务的状态 | `./scripts/service.sh status` |
| 查看最近的日志 | `journalctl -u bili-recorder -u live-study -u bili-worker -n 60 --no-pager` |
| 仅构建并发布前端 | `./scripts/publish-web.sh` |
| 更新后端或修改网段后重启网站和处理程序 | `./scripts/service.sh restart-app` |
| 停止或启动全部服务 | `./scripts/service.sh stop` 或 `./scripts/service.sh start` |
| 停止并移除服务注册，保留程序、数据和归档 | `./scripts/service.sh uninstall` |

重启网站会中断抖音录制，停止录播姬会中断 B 站录制。操作前先检查「直播监控」。旧版网站服务名可能不同，查看日志时以 `status` 的输出为准。

## 处理与恢复

- 「处理任务」中暂停队列会中断当前处理，恢复后从该任务起点重做。录制不受影响。已有视频可重新转写字幕，已有文稿可重新生成总结。清理原片后无法重新剪辑。
- 默认剪去低于 −40 dB 且持续至少 8 秒的静音，两端各保留 1 秒。全程静音或预计剪掉超过 70% 时，任务会显示「待检查」。先核对原片和「设置」中的静音参数，再重试。
- 处理程序每天在 `../runtime/backups/` 保存一份 SQLite 快照，保留最近 7 份。手动备份也会复用当天已有的快照。请另存到其他磁盘，并一起备份 B 站配置 `../runtime/recorder/config*.json` 和归档目录。抖音监控名单保存在数据库中。

```bash
# 生成或查看当天的数据库快照
../runtime/venv/bin/python -m backend.maintenance backup

# 仅在需要修复视频库索引时执行
../runtime/venv/bin/python -m backend.maintenance reindex
```

重建索引会读取归档中的场次元数据，保留已有进度，无法找回丢失的笔记和收藏。若要回退数据库，先停止全部服务，移走并保留 `../runtime/library.sqlite3` 及同名的 `-wal`、`-shm` 文件（如有），将快照复制为 `../runtime/library.sqlite3`，再重建索引并启动服务。

[接口约定](../contracts/api.md) · [开发约定](../AGENTS.md) · [录播姬构建与升级](../recorder/README.md)
