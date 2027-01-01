# SRec 版权与第三方声明

Copyright © 2026 LiveStudy contributors

SRec 自有代码按 GNU General Public License 第 3 版（SPDX `GPL-3.0-only`）发布。你可以依照 [LICENSE](LICENSE) 使用、研究、修改和再分发本软件。在适用法律允许的范围内，本软件不提供任何担保，包括适销性或特定用途适用性担保。

## 许可沿革

2026-12-26，项目[声明采用 GPLv3](https://github.com/Always1010/SRec/commit/bc33694ec5fd5d93f7c936c0d0d0d4cc4a1379fb)，同日[集成并修改了同样采用 GPLv3 的录播姬源码](https://github.com/Always1010/SRec/commit/4f99ae326b7f8ee5a1550cb5539b84534d07bd5a)。2027-01-01，项目切换到 rust-srec 并[移除内嵌的录播姬源码](https://github.com/Always1010/SRec/commit/885abb02b31f232131386c434820cf0fa77583e1)。SRec 自有代码沿用原许可。rust-srec 的 MIT 许可未要求 SRec 采用 GPLv3。

## rust-srec

Copyright (c) 2025 the rust-srec project authors

- SRec 通过本机 REST API 使用 [rust-srec v0.9.4](https://github.com/hua0512/rust-srec/tree/rust-srec-v0.9.4) 的官方独立后端进行直播监控、音视频及弹幕录制。安装脚本按版本和 SHA-256 从上游获取程序。上游采用 MIT 或 Apache-2.0 双许可证，本项目选择 [MIT](licenses/rust-srec-MIT.txt)，保留[上游 NOTICE 和 Scuffle 归属声明](licenses/rust-srec-NOTICE.txt)。
- 监控页的状态概览、筛选、录制数据与异常提示参考了上游控制台的交互，以 Vue 3 独立实现。未打包上游 React 前端。SRec 独立维护，未经上游官方发布或背书。
- 如随安装包分发上游程序，应附带上述版权、许可及第三方声明，并核对该发行版的依赖许可。

## 旧版录制引擎 BililiveRecorder（录播姬）

新部署无需安装录播姬。SRec 保留了与旧录制服务通信的接口，供已迁移的用户回退时使用。以下声明适用于曾经内嵌录播姬的历史版本。

Copyright © 2018-2026 Genteure。原项目及贡献者保留其权利。

- [上游仓库](https://github.com/BililiveRecorder/BililiveRecorder) · [v2.20.0 对应提交](https://github.com/BililiveRecorder/BililiveRecorder/tree/a27640a33bcc35e09c76111c14e1d3627805e483) · [上游 GPL 第 3 版许可](https://github.com/BililiveRecorder/BililiveRecorder/blob/v2.20.0/LICENSE)
- 2026-12-26，LiveStudy 贡献者对命令行录制服务进行源码集成和修改。保留 Core、Flv、Web、Cli 和 Cli 所需的 ToolBox。调整构建与版本标识，改用 LiveStudy 管理界面，增加每个直播间的成功检查时间。此历史版本未经上游官方发布或背书。[对应源码与构建脚本](https://github.com/Always1010/SRec/tree/beb6694b6ba7d8afb927a9e30c32f8210276ad31) 保留在 Git 历史中。
- Core 的 StreamExtensions.cs 包含改编自 [.NET Runtime](https://github.com/dotnet/runtime/blob/8a52f1e948b6f22f418817ec1068f07b8dae2aa5/src/libraries/System.Private.CoreLib/src/System/IO/Stream.cs) 的代码，保留其 [MIT 许可](licenses/dotnet-runtime.txt)。

## 其他组件

网页使用 [Vue](licenses/Vue.txt) 和 [Lucide](licenses/Lucide.txt)，保留其 MIT、ISC 及 Feather 相关声明。Python、npm 和历史版本的 NuGet 依赖各自的许可证继续适用。外部 FFmpeg、whisper.cpp、llama.cpp、模型权重和录制的内容各有独立权利与许可，本项目的 GPL 声明不授予这些内容的再分发权。

## 发布和再分发

发布源码时保留版权、许可、无担保和修改声明，附完整 GPL 第 3 版文本，并为后续修改标明日期。发布受 GPL 约束的二进制、容器或安装包时，应依照 LICENSE 第 6 条提供该版本的完整对应源码，包括构建、安装和控制脚本。通过 GitHub Releases 发布时，可在同一下载位置免费提供与构建版本一致的源码包并标明对应提交，附上随包依赖的许可和必要的源代码。只有上游链接不足以说明本项目的修改。

发布前检查依赖的再分发条件。公开仓库应仅包含代码、合成样例和构建所需文件。请勿上传运行目录、用户配置、凭据、真实监控名单、录播、数据库或备份。
