# SRec 部署指南

[返回使用指南](../README.md) · [文件位置](#文件存放在哪里) · [修改配置](#部署后修改配置) · [服务管理](#服务与更新) · [旧版迁移](#从旧录播姬迁移)

本页介绍 Ubuntu 24.04 的部署、更新和迁移。Windows x64 用户请参阅 [Windows 原生部署指南](windows.md)。

## Ubuntu 一键部署

首次安装时，把仓库克隆到工作区的 `code/` 目录，运行 [部署脚本](../scripts/deploy.py)。以下示例将 SRec 安装在 `~/SRec`。已有安装请直接查看[服务与更新](#服务与更新)或[旧版迁移](#从旧录播姬迁移)。

**运行前请确认**

- 使用 Ubuntu 24.04 和 systemd。ARM64 处理器需支持 dotprod（`grep -w asimddp /proc/cpuinfo` 有输出）。x86_64 部署脚本尚未在目标设备上实测。
- 使用有 sudo 权限的 `ubuntu` 用户。准备好 Git、Python 3.12 和 `python3.12-venv`、Node.js 22、npm、CMake、G++、Make、curl、tar 和 xz。脚本不会安装系统软件包。
- 确认原片盘和归档盘已挂载，`ubuntu` 有写权限。**归档盘可用空间必须超过 50 GiB**，处理队列才会运行。原片默认保留，请另外预留录制空间。

```bash
git clone https://github.com/Always1010/SRec.git ~/SRec/code
cd ~/SRec/code
./scripts/deploy.py
```

想先核对目录和环境，可将最后一行换成 `./scripts/deploy.py --check`。检查不会下载、写入配置或启动服务。下文所有命令都在 `code/` 中执行。

脚本会创建目录和配置，按架构下载程序并校验 SHA-256（[通用文件](artifacts.sha256)、[ARM64](linux-arm64.sha256)、[x86_64](linux-x64.sha256)），构建转写工具和网站，安装[指定版本的 rust-srec](../scripts/prepare-rust.sh)，通过 sudo 注册三个开机自启的服务。启动后会检查服务、录制引擎连接和模型文件，并打印访问地址。请勿用 sudo 运行整个脚本。

在本机打开 `http://127.0.0.1:8787/`，或在局域网内打开 `http://部署设备的局域网IP:8787/`。首次安装的「直播监控」列表为空，按[使用指南](../README.md)添加直播间即可。

> 管理后台免登录。默认允许本机、`192.168.1.0/24` 和 `192.168.31.0/24` 访问。请只允许可信设备访问，不要将 8787 端口开放到公网。录制引擎只监听 `127.0.0.1:12555`。

### 自定义部署位置和网段

要换安装位置，在克隆时把 `~/SRec` 换成目标工作区，例如 `/srv/SRec`。保留末尾的 `/code`，工作区路径仅用英文字母、数字、点、下划线和连字符。

要把原片和回放分盘存放，或使用其他局域网网段，**首次部署时**用下面的命令替换 `./scripts/deploy.py`。各选项可单独使用，也可以加上 `--check` 预览。

```bash
./scripts/deploy.py \
  --recordings /mnt/recordings/SRec \
  --archive /mnt/library/SRec \
  --networks 192.168.10.0/24,192.168.20.0/24
```

- `--recordings` 指定原始音视频和弹幕目录，`--archive` 指定处理后的回放和资料目录。两者使用独立的绝对路径，可以包含中文，不要使用空格、符号链接或相互嵌套的目录。
- `--networks` 替换默认局域网列表，自动保留本机回环地址。请同时覆盖部署设备和访问设备的 IPv4 地址。

## 文件存放在哪里

以下路径以工作区 `~/SRec/` 为起点。表中列出一键部署的默认值，实际存储路径以 `runtime/service.env` 为准。

| 内容 | 默认位置 |
| --- | --- |
| 源码、部署脚本和服务模板 | `code/`、`code/scripts/`、`code/deploy/` |
| 存储路径和允许访问的网段 | `runtime/service.env` |
| 直播原片、原始弹幕 | `runtime/rust-srec/output/场次ID/` |
| 回放、字幕、文稿、总结和处理后的弹幕 | `archive/主播名/直播标题_开播时间/` |
| 视频库索引、任务、设置、观看进度、收藏和笔记 | `runtime/library.sqlite3` |
| 视频库数据库的每日快照 | `runtime/backups/` |
| 录制引擎数据库、凭据和日志 | `runtime/rust-srec/` 下的 `engine.db`、`engine.env`、`api.key`、`admin.password` 和 `logs/` |
| 模型、第三方程序、Python 虚拟环境 | `models/`、`vendor/`、`runtime/venv/` |
| 网站当前版本、下载缓存、处理临时文件 | `releases/current/`、`runtime/downloads/`、`runtime/processing/` |
| 已注册的服务 | `/etc/systemd/system/` 下的 `rust-srec.service`、`live-study.service` 和 `bili-worker.service` |

每场回放的目录中有 `视频.mp4`，按处理进度和设置还会生成 `视频.srt`、`文稿.md`、`总结.md`、`弹幕.xml` 等。请保留 `场次.json`、`info.json` 和 `来源.json`，以便恢复索引或核对原片。

## 部署后修改配置

录制画质、弹幕开关在「直播监控」中按直播间设置。静音处理和 AI 总结在「设置」中调整。更换网段或存储位置时，编辑 `../runtime/service.env`，每行一个配置项，使用完整路径，不加引号、空格或 `~`。

```ini
BILI_ARCHIVE=/home/ubuntu/SRec/archive
SREC_OUTPUT=/home/ubuntu/SRec/runtime/rust-srec/output
BILI_NETWORKS=127.0.0.0/8,192.168.1.0/24,192.168.31.0/24
```

旧安装如果没有这个文件，归档目录默认为 `/data/share/直播录播`，原片仍在工作区的 `runtime/rust-srec/output/`。只改网段时，仅添加或修改 `BILI_NETWORKS`，不要照抄其他路径。

### 修改访问网段

将 `BILI_NETWORKS` 改为实际网段，例如 `127.0.0.0/8,192.168.10.0/24`。等当前处理任务完成后执行 `./scripts/service.sh restart-app`。如果访问返回 403，检查是否使用部署设备的局域网 IP，以及部署设备和客户端是否都在允许的网段内。

### 迁移回放和资料

改动 `BILI_ARCHIVE` 不会自动搬迁已有文件。先确认没有正在录制或处理的任务，备份配置和数据库，再将原归档目录的**内容**复制到新的空目录。以下示例从一键部署的默认位置迁移，需要 rsync。

```bash
./scripts/service.sh stop
mkdir -p /mnt/library/SRec
rsync -a ../archive/ /mnt/library/SRec/
rsync -acn --itemize-changes ../archive/ /mnt/library/SRec/
```

确认校验命令成功且没有列出差异后，将 `BILI_ARCHIVE` 改为 `/mnt/library/SRec`，执行 `./scripts/service.sh start`。在「设置」核对归档位置，再播放一场旧回放并检查字幕。验证前保留旧目录，若需回退，停服后改回原路径再启动。

### 更换原片存放位置

还没有录过直播时，可以先执行 `./scripts/service.sh stop`，修改 `SREC_OUTPUT`，再执行 `./scripts/service.sh install`，让引擎和处理程序同时使用新目录。

已有录制记录时，原始分段的绝对路径和文件标识已写入数据库。不要直接改 `SREC_OUTPUT`、移动工作区或用符号链接替换原片目录。脚本不自动迁移历史原片，跨盘复制还可能触发文件变更检查。建议首次安装时就选好原片盘。

## 服务与更新

`rust-srec` 负责监控和录制，`live-study` 提供管理后台和回放，`bili-worker` 负责处理与归档。更新代码前请备份数据，检查依赖或服务模板是否有变化。只有前端变动时单独发布网站即可，只有后端代码变动时使用 `restart-app`。

| 操作 | 命令 |
| --- | --- |
| 查看三个服务的状态 | `./scripts/service.sh status` |
| 查看最近的日志 | `journalctl -u rust-srec -u live-study -u bili-worker -n 60 --no-pager` |
| 仅构建并发布前端 | `./scripts/publish-web.sh` |
| 重启网站和处理程序 | `./scripts/service.sh restart-app` |
| 停止或启动全部服务 | `./scripts/service.sh stop` 或 `./scripts/service.sh start` |
| 停止并移除服务注册，保留程序、数据和归档 | `./scripts/service.sh uninstall` |

重启网站不会停止 rust-srec 录制。重启或停止 rust-srec 会中断两个平台的录制，操作前先检查「直播监控」。旧版网站服务名可能不同，查看日志时以 `status` 的输出为准。

### 首次部署中断怎么办

- 下载或构建失败时，核对报错、网络和磁盘空间。可以从已有主机复制同版本的 `runtime/downloads/` 和 `models/`，再用相同参数重试。脚本不会覆盖不同的 `service.env`。
- 已生成 `releases/current/index.html`，但尚未注册服务时，核对配置后执行 `./scripts/service.sh install`，再运行 `./scripts/service.sh status`。
- 已有同名服务或数据库时，一键脚本会停止。先核对服务所属工作区和日志。只有确认属于本次未完成的安装，才继续执行 `./scripts/service.sh install`。不要删除数据库、凭据或其他实例的服务来绕过检查。

## 处理、备份与恢复

- 处理程序空闲时约每 15 秒查询一次已结束的场次，待分段清单稳定约 100 秒后开始处理。原片不会自动删除。清理前请确认任务已归档，核对成品、原始弹幕和 `来源.json` 中的校验值。
- 首次启动时脚本会更换录制引擎的管理员密码。请成套备份 `engine.db`、`engine.env`、`api.key` 和 `admin.password`，不要公开或提交这些文件。备份运行中的 SQLite 时使用在线备份接口。
- 「处理任务」中暂停队列会中断当前处理，恢复后从该任务起点重做。录制不受影响。已有视频可重新转写字幕，已有文稿可重新生成总结。清理原片后无法重新剪辑。
- 默认剪去低于 −40 dB 且持续至少 8 秒的静音，两端各保留 1 秒。全程静音或预计剪掉超过 70% 时，任务会显示「待检查」。先核对原片和「设置」中的静音参数，再重试。
- 处理程序每天在 `../runtime/backups/` 保存一份 SQLite 快照，保留最近 7 份。手动备份也会复用当天已有的快照。请另存到其他磁盘，并一起备份 rust-srec 的数据库、密钥、原片和归档目录。旧模式回退还需要 `../runtime/recorder/config*.json` 和原有二进制程序。

```bash
# 生成或查看当天的数据库快照
./scripts/service.sh backup

# 仅在需要修复视频库索引时执行
./scripts/service.sh reindex
```

重建索引会读取归档中的场次元数据，保留已有进度，无法找回丢失的笔记和收藏。若要回退数据库，先停止全部服务，移走并保留 `../runtime/library.sqlite3` 及同名的 `-wal`、`-shm` 文件（如有），将快照复制为 `../runtime/library.sqlite3`，再重建索引并启动服务。

## 从旧录播姬迁移

先更新工作区代码。迁移只适用于按本项目方式安装的 ubuntu 用户及 systemd 服务，旧版网站可能名为 `bili-study.service`。请先确保两平台都未开播、没有待处理任务，且旧服务可访问。若已有另一个 rust-srec 实例，不要共用其数据库、端口或工作目录。

```bash
./scripts/service.sh migrate
./scripts/publish-web.sh
```

脚本创建 `runtime/migration.XXXXXXXX/`，备份 SQLite、旧引擎配置、网站环境文件（如有）、三份服务单元及旧前端位置。它先将房间以停用状态导入，再核对平台、开播状态和队列，随后切换服务。B 站沿用原弹幕选项，抖音沿用网站的默认弹幕选项。不会迁移平台登录凭据。切换后在「直播监控」核对两个平台的最近检查、画质和弹幕设置。观察首场直播及回放，确认音视频、弹幕、字幕和总结正常后再处理旧安装文件。

如需回退到旧引擎，请先等录制与处理全部结束，再把实际备份目录传给 `./scripts/service.sh rollback ../runtime/migration.XXXXXXXX`。脚本恢复旧单元和旧监控配置的使用，保留当前网站、兼容数据库和历史归档。两个引擎的监控修改不会自动互相同步。请勿用迁移前数据库覆盖新笔记或播放进度。新机器无需运行迁移。

[接口约定](../contracts/api.md) · [开发约定](../AGENTS.md) · [旧版录播姬源码及构建说明](https://github.com/Always1010/SRec/tree/beb6694b6ba7d8afb927a9e30c32f8210276ad31/recorder)
