# LiveStudy 的 B 站录制服务

基于 [BililiveRecorder v2.20.0](https://github.com/BililiveRecorder/BililiveRecorder/tree/a27640a33bcc35e09c76111c14e1d3627805e483)，Copyright © 2018-2026 Genteure 及上游贡献者。修改版采用 [GPL 第 3 版](../LICENSE)，无担保。另见 [版权与再分发说明](../NOTICE.md)。

[上游源码归档](https://codeload.github.com/BililiveRecorder/BililiveRecorder/tar.gz/a27640a33bcc35e09c76111c14e1d3627805e483) 的 SHA-256 为 `dd56f93c2186514aa4446225b9ffc5f3de87d0c4aec583fa02d61791b7c7367f`。这里保留编译本机录制服务需要的源码。更新时核对上游版本和许可，重新评估下列改动，不要引入个人配置或上游真实房间样例。

## 2026-12-26 的修改

- 保留 Core 的直播状态请求、弹幕事件与录制流程，Flv 负责流处理，Cli 作为入口并引用 ToolBox。Web 提供本机 GraphQL 控制、只读的 `/api/version` 和 `/api/room`。只接受本机回环请求，拒绝带 Origin 的浏览器请求。原版独立管理站点、文件浏览、日志查看、Swagger 和其他 REST 管理接口未包含在内。
- 每个房间成功获取平台状态时更新 `lastCheckedAt`，首次成功前为空。查询 GraphQL 不会更新它。全局和房间配置沿用原格式，写入时使用同目录临时文件并保留上一份备份。
- 面向 Linux ARM64，使用 .NET 8 SDK 和 NuGet 锁文件。去除上游 GitVersion 对完整仓库历史的依赖，版本标为 `2.20.0-livestudy.1`。清理行尾空白并统一文本编码。保留配置生成器，移除其上游解决方案专用的格式化步骤。修改配置模型时在 `config_gen/` 中运行 `npm ci` 和 `npm run build` 并检查生成文件。普通构建直接使用已提交的生成文件。

## 编译和切换

将[微软 .NET 8 SDK](https://dotnet.microsoft.com/download/dotnet/8.0) 8.0.428 Linux ARM64 归档按官方 SHA-512 校验后解压到工作区的 `runtime/dotnet/`，或使用已安装且符合 `global.json` 的 SDK。构建还需要 Python 3。以下命令从 Git 根目录执行。

```bash
build=$(./scripts/build-recorder.sh)
echo "$build"
```

脚本按锁文件还原依赖并自包含发布到独立的 `../vendor/recorder-build.*` 目录。构建缓存位于 `../runtime/` 及各项目的 `bin/`、`obj/`。生成目录含项目许可、`licenses/nuget.json` 依赖清单及包中附带的许可文件。单独发行程序前还需复核没有随包提供许可全文的依赖、对应源码和其他再分发要求。

首次安装由 `scripts/prepare.sh` 建立 `../vendor/recorder` 链接。重新构建不会切换现有服务。可先用临时空目录运行，另开终端检查版本和空列表，完成后按 Ctrl+C 退出。

```bash
work=$(mktemp -d ../runtime/check.XXXXXXXX)
"$build/BililiveRecorder.Cli" run "$(realpath "$work")" --bind http://127.0.0.1:19536 --enable-file-browser false
# 另一个终端
curl -fsS http://127.0.0.1:19536/api/version
curl -fsS http://127.0.0.1:19536/api/room
```

升级前确认没有直播录制，备份 `runtime/recorder/config*.json`、数据库和当前程序或链接。停止 `bili-recorder`，保留旧目录，将 `vendor/recorder` 链接指向新目录再启动。核验版本、房间及自动录制设置。回退时停服，恢复原目录或链接再启动。运行服务无需 SDK，不要删除正在使用的构建目录。
