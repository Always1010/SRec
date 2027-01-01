# 在 Windows 上运行 SRec

[返回使用指南](../README.md) · [Ubuntu 部署指南](README.md)

Windows x64 原生部署目前为**实验性支持**。已核对下载包和校验值，尚未在 Windows 上完成整套安装、录制和回放验证。建议先在新目录试用，保留已有安装和数据。

如果只想从 Windows 电脑访问已运行的 SRec，直接在浏览器中打开部署设备的局域网地址即可。

## 首次安装

准备 64 位 Python 3.12（含 `py` 启动器和 venv）、Git、Node.js 22 和 npm、curl.exe、CMake，以及 Visual Studio 2022 或其 Build Tools。编译 whisper.cpp 需要「使用 C++ 的桌面开发」工作负载、MSVC x64 工具和 Windows SDK。部署脚本不会代装这些系统工具。

使用自己有写入权限的短路径，例如 `C:\SRec`。工作区路径仅用英文字母、数字、点、下划线和连字符。请限制其他用户访问该目录，尤其是保存引擎密钥的 `runtime\rust-srec`。归档盘可用空间需超过 **50 GiB** 才会处理回放。请为录制和排队中的原片预留空间。新录制的原始视频默认在归档校验通过后清理。要保留原片，请在开播前开启「设置 → 保留原片」。

在 PowerShell 中执行以下命令。最后一行只检查环境、路径和端口，不会下载或启动程序。

```powershell
git clone https://github.com/Always1010/SRec.git C:\SRec\code
Set-Location C:\SRec\code
py -3.12 -X utf8 scripts\deploy.py --check
```

检查通过后，在同一目录执行首次安装。

```powershell
py -3.12 -X utf8 scripts\deploy.py
```

默认原片目录为 `C:\SRec\runtime\rust-srec\output`，回放和资料保存在 `C:\SRec\archive`。要分盘存储或更换网段，用下面的命令替换上面的安装命令。可以先附加 `--check` 预览。

```powershell
py -3.12 -X utf8 scripts\deploy.py --recordings D:\原片 --archive E:\回放 --networks 192.168.10.0/24
```

存储目录请使用带盘符的本地绝对路径，避免空格、符号链接和目录联接。两个目录不能相同或嵌套。首次录制后请保留原片路径，录制引擎会记录文件位置。

脚本下载并校验[通用文件](artifacts.sha256)和 [Windows 程序](windows-x64.sha256)，编译转写工具，在工作区创建 Python 虚拟环境，构建网站并启动录制引擎、管理后台和处理程序。首次启动成功后，打开 `http://127.0.0.1:8787/`，按[使用指南](../README.md#设置自动录制)添加直播间。

> 管理后台免登录。默认允许本机以及 `192.168.1.0/24`、`192.168.31.0/24` 两个网段。需要局域网访问时，请只允许可信专用网络访问 TCP 8787，勿向公网开放。录制引擎仅监听 `127.0.0.1:12555`。

## 日常使用

安装后可以双击 `code\srec.cmd` 启动，也可以在 `code` 目录下使用 PowerShell。关闭浏览器或终端后，SRec 继续在后台运行。停止前先确认没有正在录制或处理的任务。

| 操作 | 命令 |
| --- | --- |
| 启动、查看状态、停止 | `.\srec.cmd start`、`.\srec.cmd status`、`.\srec.cmd stop` |
| 开启或关闭当前用户登录自启 | `.\srec.cmd enable`、`.\srec.cmd disable` |
| 查看最近的启动和运行日志 | `Get-Content ..\runtime\logs\windows.log -Tail 60 -Encoding UTF8` |
| 构建并更新网站 | `.\srec.cmd build-web` |
| 备份视频库数据库、重建索引 | `.\srec.cmd backup`、`.\srec.cmd reindex` |

登录自启默认关闭。开启后，脚本只在当前用户的注册表 `Run` 项下添加本工作区的启动命令。注销会结束该会话。若需要在开机后、登录前运行，可在 Windows 任务计划程序中创建「启动时」任务，选择有工作区和存储目录权限的普通用户，设置「不管用户是否登录都要运行」，启动程序填 `C:\SRec\code\srec.cmd`，参数填 `start`。请只选一种自启方式。

修改访问范围时，先停止 SRec，编辑 `..\runtime\service.env` 中的 `BILI_NETWORKS`，按 UTF-8 保存，再重新启动。网段需同时涵盖部署设备和访问设备，本机回环地址会自动保留。

下载或编译中断时，可以用原参数重试。如果已生成 `releases\current\index.html` 或数据库，请先查看日志并使用 `.\srec.cmd start`，不要删除数据库或密钥。任一受管进程异常退出时，其余进程也会停止，请排查日志后重新启动。文件布局和备份范围见[文件存放在哪里](README.md#文件存放在哪里)，其中 systemd 服务仅用于 Ubuntu。
