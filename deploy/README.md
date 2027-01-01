# SRec 部署与维护

[返回使用指南](../README.md)

## 首次安装

安装脚本面向 Ubuntu 24.04 ARM64，要求处理器支持 dotprod（`/proc/cpuinfo` 中有 `asimddp`）。使用有 sudo 权限的 `ubuntu` 用户执行，工作区路径只用英文字母、数字、点、下划线和连字符。

- 准备 Git、Python 3.12 和 venv、Node.js 22、npm、CMake、G++、Make、curl、tar 和 xz。新安装使用官方 rust-srec v0.9.4 Linux ARM64 后端，无需 .NET、Rust 工具链或上游前端。
- 确认 `ubuntu` 能创建并写入 `/data/share/直播录播/`，归档盘剩余空间须超过 50 GiB 才会开始处理视频。
- 网站免登录。默认允许本机回环、`192.168.1.0/24` 和 `192.168.31.0/24`。使用其他网段时，请在启动前按下文配置访问范围。

将仓库克隆到工作区下的 **`code/`** 目录，脚本依赖这个目录名。以下以 `~/SRec` 为工作区，克隆后在 `~/SRec/code` 下执行命令。

```bash
git clone https://github.com/Always1010/SRec.git ~/SRec/code
cd ~/SRec/code
./scripts/prepare.sh
```

准备脚本下载并[校验程序和模型](artifacts.sha256)，安装[指定版本的 rust-srec](../scripts/prepare-rust.sh)，构建转写工具和网站。源码以外的文件放在 `code/` 同级的 `vendor/`、`models/`、`releases/` 和 `runtime/` 中。若下载地址失效，可从已有主机复制同版本的 `runtime/downloads/` 和 `models/` 后重试。

如需调整网段，在 `../runtime/service.env` 中设置 `BILI_NETWORKS`。例如，服务器和客户端都在 `192.168.10.0/24` 时使用以下配置。保留回环地址供本机服务检查。

```ini
BILI_NETWORKS=127.0.0.0/8,192.168.10.0/24
```

注册并启动三个 systemd 服务，检查状态。

```bash
./scripts/service.sh install
./scripts/service.sh status
```

打开 `http://服务器内网IP:8787/`，在「设置」检查录制引擎连接、语音识别和总结模型。首次安装的监控列表为空。若返回 403，请用服务器内网 IP 访问，并确认服务端和客户端地址都在允许的网段内。

## 从旧录播姬迁移

先更新工作区代码。迁移只适用于按本项目方式安装的 ubuntu 用户及 systemd 服务，旧版网站可能名为 `bili-study.service`。请先确保两平台都未开播、没有待处理任务，且旧服务可访问。若已有另一个 rust-srec 实例，不要共用其数据库、端口或工作目录。

```bash
./scripts/service.sh migrate
./scripts/publish-web.sh
```

脚本创建 `runtime/migration.XXXXXXXX/`，备份 SQLite、旧引擎配置、网站环境文件（如有）、三份服务单元及旧前端位置。它先将房间以停用状态导入，再核对平台、开播状态和队列，随后切换服务。B 站沿用原弹幕选项，抖音沿用网站的默认弹幕选项。不会迁移平台登录凭据。切换后在「直播监控」核对两个平台的最近检查、画质和弹幕设置。观察首场直播及回放，确认音视频、弹幕、字幕和总结正常后再处理旧安装文件。

如需回退到旧引擎，请先等录制与处理全部结束，再把实际备份目录传给 `./scripts/service.sh rollback ../runtime/migration.XXXXXXXX`。脚本恢复旧单元和旧监控配置的使用，保留当前网站、兼容数据库和历史归档。两个引擎的监控修改不会自动互相同步。请勿用迁移前数据库覆盖新笔记或播放进度。新机器无需运行迁移。

## 服务与更新

rust-srec 只监听 `127.0.0.1:12555`，服务以独立设备视图执行 CPU 录制。网站仅接受 B 站和抖音的房间标识和链接，不提供上游通用代理。安装脚本首次启动时更换管理员密码，密钥和密码保存在 `runtime/rust-srec/` 下的 `engine.env`、`api.key`、`admin.password`。这些文件和 `engine.db` 需要成套保护、备份，不能提交、截图、发给浏览器或复制到公开目录。备份运行中的 SQLite 请使用在线备份接口。

服务启动后，SRec 每隔约 15 秒在处理程序空闲时查询新场次。每场的分段按上游序号排序，配对同名 XML，文件清单保持稳定约 100 秒后才处理。分段和原始弹幕保存在 `runtime/rust-srec/output/{session_id}/`，不配置上游转码、云上传或自动删除。原片默认保留，会持续占用磁盘。清理前请核对任务「归档完成」、成品、原始弹幕及「来源.json」校验值，确保不再需要原片。删除后无法重新剪辑。

| 操作 | 命令 |
| --- | --- |
| 查看三个服务的状态 | `./scripts/service.sh status` |
| 查看最近的日志 | `journalctl -u rust-srec -u live-study -u bili-worker -n 60 --no-pager` |
| 仅构建并发布前端 | `./scripts/publish-web.sh` |
| 更新后端或修改网段后重启网站和处理程序 | `./scripts/service.sh restart-app` |
| 停止或启动全部服务 | `./scripts/service.sh stop` 或 `./scripts/service.sh start` |
| 停止并移除服务注册，保留程序、数据和归档 | `./scripts/service.sh uninstall` |

重启网站不会停止 rust-srec 录制。重启或停止 rust-srec 会中断两个平台的录制，操作前先检查「直播监控」。旧版网站服务名可能不同，查看日志时以 `status` 的输出为准。

## 处理与恢复

- 「处理任务」中暂停队列会中断当前处理，恢复后从该任务起点重做。录制不受影响。已有视频可重新转写字幕，已有文稿可重新生成总结。清理原片后无法重新剪辑。
- 默认剪去低于 −40 dB 且持续至少 8 秒的静音，两端各保留 1 秒。全程静音或预计剪掉超过 70% 时，任务会显示「待检查」。先核对原片和「设置」中的静音参数，再重试。
- 处理程序每天在 `../runtime/backups/` 保存一份 SQLite 快照，保留最近 7 份。手动备份也会复用当天已有的快照。请另存到其他磁盘，并一起备份 rust-srec 的数据库、密钥、原片和归档目录。旧模式回退还需要 `../runtime/recorder/config*.json` 和原有二进制程序。

```bash
# 生成或查看当天的数据库快照
../runtime/venv/bin/python -m backend.maintenance backup

# 仅在需要修复视频库索引时执行
../runtime/venv/bin/python -m backend.maintenance reindex
```

重建索引会读取归档中的场次元数据，保留已有进度，无法找回丢失的笔记和收藏。若要回退数据库，先停止全部服务，移走并保留 `../runtime/library.sqlite3` 及同名的 `-wal`、`-shm` 文件（如有），将快照复制为 `../runtime/library.sqlite3`，再重建索引并启动服务。

[接口约定](../contracts/api.md) · [开发约定](../AGENTS.md) · [旧版录播姬源码及构建说明](https://github.com/Always1010/SRec/tree/beb6694b6ba7d8afb927a9e30c32f8210276ad31/recorder)
